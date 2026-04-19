"""Orchestrator — coordena gravação, conexão e teste do THW."""

import logging
import threading
import time
from enum import Enum, auto
from typing import Callable, Dict, List, Optional

from core.flasher import flash
from core.serial_reader import SerialReader
from core.validator import validate_sample_basic, validate_averages

log = logging.getLogger(__name__)

# Quantas amostras iniciais para verificar early-fail
EARLY_FAIL_WINDOW = 10

# Consecutive invalid samples during test → immediate fail
CONSEC_INVALID_LIMIT = 10

# Max consecutive bad lines before declaring communication error
MAX_BAD_LINES = 15

# If no valid sample arrives within this many seconds → comm error
COMM_WATCHDOG_S = 5.0


class TestResult(Enum):
    PASS = auto()
    FAIL = auto()
    TIMEOUT = auto()
    BAD_FW = auto()
    CANCELLED = auto()
    COMM_ERROR = auto()


class State(Enum):
    DISCONNECTED = auto()
    CONNECTING = auto()
    CONNECTED = auto()
    TESTING = auto()
    FLASHING = auto()
    ERROR = auto()


class Orchestrator:
    """High-level controller that the UI talks to."""

    def __init__(self, config: Dict):
        self.config = config
        self.flash_ok = False
        self.state = State.DISCONNECTED

        self._reader: Optional[SerialReader] = None
        self._cancel_event = threading.Event()
        self._first_sample_event = threading.Event()

        # Comm health tracking
        self._last_valid_sample_time: float = 0.0
        self._consecutive_bad_lines: int = 0
        self._comm_healthy: bool = False

        # Test state
        self._test_samples: List[Dict] = []
        self._test_lock = threading.Lock()
        self._test_done_event = threading.Event()
        self._consec_invalid: int = 0  # consecutive invalid samples during test

        # Callbacks set by the UI
        self.on_flash_step: Optional[Callable[[int, int, str], None]] = None
        self.on_flash_done: Optional[Callable[[bool], None]] = None
        self.on_sample: Optional[Callable[[Dict], None]] = None
        self.on_test_done: Optional[Callable[[TestResult, List[str], Optional[Dict]], None]] = None
        self.on_log: Optional[Callable[[str], None]] = None
        self.on_countdown: Optional[Callable[[int], None]] = None
        self.on_connected: Optional[Callable[[bool, str], None]] = None
        self.on_comm_lost: Optional[Callable[[], None]] = None
        self.on_raw_line: Optional[Callable[[str], None]] = None

    # ── Conexão ─────────────────────────────────────────────────────

    def connect(self) -> None:
        """Open serial port and validate communication before declaring connected."""
        self._cancel_event.clear()
        self._first_sample_event.clear()
        self._consecutive_bad_lines = 0
        self._comm_healthy = False
        self.state = State.CONNECTING
        threading.Thread(target=self._connect_worker, daemon=True).start()

    def _connect_worker(self) -> None:
        port = self.config.get("porta_serial", "/dev/ttyUSB0")
        baud = self.config.get("baudrate", 115200)

        self._emit_log(f"Conectando a {port} @ {baud}...")

        self._reader = SerialReader(
            port=port,
            baudrate=baud,
            on_sample=self._handle_sample,
            on_raw_line=self._handle_raw_line,
            on_bad_line=self._handle_bad_line,
            on_error=self._handle_reader_error,
        )
        self._reader.start()

        # Wait up to 5s for first valid (structurally complete) sample
        got_data = self._first_sample_event.wait(timeout=5)
        if self._cancel_event.is_set():
            return

        if got_data and self._comm_healthy:
            self.state = State.CONNECTED
            self._emit_log(f"Conectado em {port}")
            if self.on_connected:
                self.on_connected(True, port)
        else:
            self._reader.stop()
            self._reader = None
            self.state = State.ERROR
            msg = f"Sem resposta válida da Jiga em {port} — verifique conexão e baudrate"
            self._emit_log(msg)
            if self.on_connected:
                self.on_connected(False, msg)

    def disconnect(self) -> None:
        """Close serial port."""
        if self._reader:
            self._reader.stop()
            self._reader = None
        self._comm_healthy = False
        self.state = State.DISCONNECTED

    def _handle_sample(self, sample: Dict) -> None:
        """Called by SerialReader for every valid, structurally-complete JSON."""
        now = time.monotonic()
        self._last_valid_sample_time = now
        self._consecutive_bad_lines = 0
        self._comm_healthy = True

        # Signal first valid sample for connection handshake
        if not self._first_sample_event.is_set():
            self._first_sample_event.set()

        # Only forward to UI if connected or testing
        if self.state not in (State.CONNECTED, State.TESTING):
            return

        # Only update Leitura Atual (on_sample) during TESTING
        if self.state == State.TESTING:
            if self.on_sample:
                self.on_sample(sample)

        # During testing, accumulate samples and check health
        if self.state == State.TESTING:
            with self._test_lock:
                self._test_samples.append(sample)
                n = len(self._test_samples)

            # Check if sample is fully valid (both flags ok)
            ok_sample, _ = validate_sample_basic(sample)
            if ok_sample:
                self._consec_invalid = 0
            else:
                self._consec_invalid += 1
                if self._consec_invalid >= CONSEC_INVALID_LIMIT:
                    reasons = [f"{CONSEC_INVALID_LIMIT} amostras inválidas consecutivas"]
                    if not sample.get("valid", False):
                        reasons.append("THW desconectado (valid=false)")
                    if sample.get("status") is None:
                        reasons.append("ADC sem leitura (status=null)")
                    self._emit_log(f"REPROVADO: {'; '.join(reasons)}")
                    self._test_done_event.set()
                    self.state = State.CONNECTED if self._comm_healthy else State.ERROR
                    if self.on_test_done:
                        self.on_test_done(TestResult.FAIL, reasons, None)
                    return

            # Early fail check (first N samples)
            if n == EARLY_FAIL_WINDOW:
                self._check_early_fail()

    def _handle_raw_line(self, line: str) -> None:
        """Called for every raw line from serial — bypass log (raw/diagnostic)."""
        if self.state not in (State.CONNECTING, State.CONNECTED, State.TESTING):
            return

        # Any raw data arriving = proof of communication (for connection handshake)
        if not self._first_sample_event.is_set():
            self._comm_healthy = True
            self._first_sample_event.set()

        if self.on_raw_line:
            self.on_raw_line(line)

    def _handle_bad_line(self, line: str) -> None:
        # During CONNECTING or CONNECTED: pure bypass, no rules
        if self.state in (State.CONNECTING, State.CONNECTED):
            self._consecutive_bad_lines = 0
            return

        # Only count bad lines during TESTING
        self._consecutive_bad_lines += 1
        if self._consecutive_bad_lines <= 5:
            self._emit_log(f"[sync] {line[:60]}")

        # Too many bad lines → communication problem
        if self._consecutive_bad_lines >= MAX_BAD_LINES:
            self._on_comm_failure(
                f"Comunicação perdida: {MAX_BAD_LINES} linhas inválidas consecutivas"
            )

    def _handle_reader_error(self, msg: str) -> None:
        """Serial port error (disconnect, OS error, etc)."""
        self._on_comm_failure(f"Erro serial: {msg}")

    def _on_comm_failure(self, msg: str) -> None:
        """Handle any communication failure — abort test, go to ERROR."""
        self._comm_healthy = False
        self._emit_log(msg)

        was_testing = self.state == State.TESTING

        self.state = State.ERROR

        # Stop reader safely — cannot join from the reader's own thread
        if self._reader:
            self._reader.signal_stop()
            self._reader = None

        if was_testing:
            self._test_done_event.set()
            if self.on_test_done:
                self.on_test_done(TestResult.COMM_ERROR, [msg], None)

        if self.on_comm_lost:
            self.on_comm_lost()

    # ── Gravação ────────────────────────────────────────────────────

    def start_flash(self) -> None:
        self._cancel_event.clear()
        self.state = State.FLASHING
        threading.Thread(target=self._flash_worker, daemon=True).start()

    def _flash_worker(self) -> None:
        commands = self.config.get("flash_commands", [])
        if not commands:
            self._emit_log("Nenhum comando de gravação configurado")
            self.flash_ok = False
            if self.on_flash_done:
                self.on_flash_done(False)
            return

        self._emit_log("Iniciando gravação...")
        cwd = self.config.get("exe_dir", None)
        ok = flash(commands, on_step=self._on_flash_step_internal,
                   cancel_event=self._cancel_event, cwd=cwd)
        if self._cancel_event.is_set():
            self._emit_log("Gravação cancelada")
            self.flash_ok = False
            self.state = State.DISCONNECTED
            if self.on_flash_done:
                self.on_flash_done(False)
            return
        self.flash_ok = ok
        self.state = State.CONNECTED if (self._reader and self._comm_healthy) else State.DISCONNECTED
        self._emit_log("Gravação " + ("OK" if ok else "FALHOU"))
        if self.on_flash_done:
            self.on_flash_done(ok)

    def _on_flash_step_internal(self, cur: int, total: int, desc: str) -> None:
        self._emit_log(f"Flash [{cur}/{total}] {desc}")
        if self.on_flash_step:
            self.on_flash_step(cur, total, desc)

    # ── Teste ───────────────────────────────────────────────────────

    def start_test(self) -> None:
        if self.state != State.CONNECTED:
            self._emit_log("Conecte à porta serial antes de testar")
            return
        if not self._comm_healthy:
            self._emit_log("Comunicação inválida — reconecte antes de testar")
            return
        self._cancel_event.clear()
        self._test_done_event.clear()
        self._consec_invalid = 0
        with self._test_lock:
            self._test_samples = []
        self.state = State.TESTING
        threading.Thread(target=self._test_worker, daemon=True).start()

    def _test_worker(self) -> None:
        timeout = self.config.get("timeout_teste", 60)
        self._emit_log(f"Teste iniciado ({timeout}s)")

        start = time.monotonic()

        # Countdown loop — also checks comm watchdog
        while not self._cancel_event.is_set() and not self._test_done_event.is_set():
            elapsed = time.monotonic() - start
            remaining = max(0, int(timeout - elapsed))
            if self.on_countdown:
                self.on_countdown(remaining)

            # Comm watchdog: no valid sample for too long → abort
            if self._last_valid_sample_time > 0:
                since_last = time.monotonic() - self._last_valid_sample_time
                if since_last > COMM_WATCHDOG_S:
                    self._on_comm_failure(
                        f"Timeout: sem dados válidos por {COMM_WATCHDOG_S:.0f}s durante teste"
                    )
                    return

            if remaining <= 0:
                break
            self._test_done_event.wait(timeout=1)

        if self._cancel_event.is_set():
            self._emit_log("Teste cancelado")
            self.state = State.DISCONNECTED
            if self.on_test_done:
                self.on_test_done(TestResult.CANCELLED, ["Cancelado pelo usuário"], None)
            return

        if self._test_done_event.is_set():
            # Early fail or comm error already triggered
            return

        # Timer expired — compute final result
        self._finalize_test()

    def _finalize_test(self) -> None:
        with self._test_lock:
            samples = list(self._test_samples)

        if not samples:
            self._emit_log("Nenhuma amostra coletada")
            self.state = State.CONNECTED if self._comm_healthy else State.ERROR
            if self.on_test_done:
                self.on_test_done(TestResult.TIMEOUT, ["Nenhuma amostra recebida"], None)
            return

        # Compute averages of valid samples
        avgs, count = self._compute_averages(samples)
        self._emit_log(
            f"Teste finalizado: {count} amostras válidas de {len(samples)} total"
        )

        if count == 0:
            self.state = State.CONNECTED if self._comm_healthy else State.ERROR
            if self.on_test_done:
                self.on_test_done(TestResult.FAIL, ["Nenhuma amostra válida coletada"], None)
            return

        passed, reasons = validate_averages(avgs, self.config)
        result = TestResult.PASS if passed else TestResult.FAIL

        self._emit_log(
            f"Média final: V={avgs.get('tensao', 0):.2f}  "
            f"I={avgs.get('corrente', 0):.2f}  "
            f"T={avgs.get('temp', 0):.1f}  "
            f"U={avgs.get('umi', 0):.1f}"
        )
        self._emit_log(f"Resultado: {'APROVADO' if passed else 'REPROVADO'}")
        if reasons:
            self._emit_log(f"Motivo: {'; '.join(reasons)}")

        self.state = State.CONNECTED if self._comm_healthy else State.ERROR
        if self.on_test_done:
            self.on_test_done(result, reasons, avgs)

    def _check_early_fail(self) -> None:
        """After EARLY_FAIL_WINDOW samples, fail if none are fully valid."""
        with self._test_lock:
            samples = list(self._test_samples[:EARLY_FAIL_WINDOW])

        good = 0
        for s in samples:
            ok, _ = validate_sample_basic(s)
            if ok:
                good += 1

        if good == 0:
            reasons = ["Nenhuma amostra válida nas primeiras "
                       f"{EARLY_FAIL_WINDOW} leituras"]

            # Diagnose
            has_thw = any(s.get("valid", False) for s in samples)
            has_adc = any(s.get("status") is not None for s in samples)
            if not has_thw:
                reasons.append("THW sem comunicação (valid=false)")
            if not has_adc:
                reasons.append("ADC sem leitura (status=null)")

            self._emit_log(f"REPROVADO (early fail): {'; '.join(reasons)}")
            self._test_done_event.set()
            self.state = State.CONNECTED if self._comm_healthy else State.ERROR
            if self.on_test_done:
                self.on_test_done(TestResult.FAIL, reasons, None)

    @staticmethod
    def _compute_averages(samples: List[Dict]) -> tuple:
        """Compute averages of valid samples. Returns (avgs_dict, count)."""
        keys = ["tensao", "corrente", "temp", "umi"]
        sums = {k: 0.0 for k in keys}
        count = 0

        for s in samples:
            ok, _ = validate_sample_basic(s)
            if not ok:
                continue
            for k in keys:
                val = s.get(k)
                if val is not None:
                    sums[k] += val
            count += 1

        if count == 0:
            return {k: 0.0 for k in keys}, 0

        avgs = {k: sums[k] / count for k in keys}
        return avgs, count

    # ── Controle ────────────────────────────────────────────────────

    def cancel(self) -> None:
        """Full reset: cancel everything, disconnect, clean state."""
        self._cancel_event.set()
        self._test_done_event.set()
        if self._reader:
            self._reader.stop()
            self._reader = None
        self._first_sample_event.clear()
        self._comm_healthy = False
        self._consecutive_bad_lines = 0
        self._consec_invalid = 0
        with self._test_lock:
            self._test_samples = []
        self.state = State.DISCONNECTED
        self._emit_log("Reset completo")

    def stop(self) -> None:
        """Alias for clean shutdown."""
        self.cancel()

    def _emit_log(self, msg: str) -> None:
        log.info(msg)
        if self.on_log:
            self.on_log(msg)
