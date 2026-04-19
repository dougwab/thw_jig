"""Serial Reader — lê JSON contínuo da Jiga via porta serial."""

import json
import logging
import re
import threading
import time
from typing import Callable, Dict, Optional

import serial

log = logging.getLogger(__name__)

# Regex to find the LAST complete JSON object in a corrupted line.
_JSON_RE = re.compile(r'\{[^{}]+\}')

# Required keys in a valid sample
_REQUIRED_KEYS = {"ts", "tensao", "corrente", "temp", "umi", "valid"}


def _is_valid_sample(sample: Dict) -> bool:
    """Check that the sample has all required fields and sane types."""
    if not isinstance(sample, dict):
        return False
    if not _REQUIRED_KEYS.issubset(sample.keys()):
        return False
    # Basic type checks
    for k in ("tensao", "corrente", "temp", "umi"):
        v = sample.get(k)
        if not isinstance(v, (int, float)):
            return False
    if not isinstance(sample.get("valid"), bool):
        return False
    return True


class SerialReader:
    """Non-blocking serial reader that delivers parsed JSON samples."""

    def __init__(
        self,
        port: str,
        baudrate: int = 115200,
        on_sample: Optional[Callable[[Dict], None]] = None,
        on_raw_line: Optional[Callable[[str], None]] = None,
        on_bad_line: Optional[Callable[[str], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ):
        self.port = port
        self.baudrate = baudrate
        self.on_sample = on_sample
        self.on_raw_line = on_raw_line
        self.on_bad_line = on_bad_line
        self.on_error = on_error

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._ser: Optional[serial.Serial] = None

    # ── public ──────────────────────────────────────────────────────

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        """Open the port and begin reading in a background thread."""
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Signal the reader to stop and wait for cleanup."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            # Don't join from the reader's own thread
            if threading.current_thread() is not self._thread:
                self._thread.join(timeout=3)
        self._close_port()

    def signal_stop(self) -> None:
        """Signal stop without joining — safe to call from the reader thread."""
        self._stop_event.set()

    # ── internals ───────────────────────────────────────────────────

    def _open_port(self) -> bool:
        try:
            self._ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=1,
            )
            # Flush stale data
            self._ser.reset_input_buffer()
            time.sleep(0.2)
            self._ser.reset_input_buffer()

            # Discard 2 initial fragments (not 5 — avoid long wait)
            for _ in range(2):
                self._ser.readline()

            log.info("Porta %s aberta @ %d baud", self.port, self.baudrate)
            return True
        except serial.SerialException as exc:
            msg = f"Erro ao abrir porta {self.port}: {exc}"
            log.error(msg)
            if self.on_error:
                self.on_error(msg)
            return False

    def _close_port(self) -> None:
        if self._ser and self._ser.is_open:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    def _parse_line(self, line: str) -> Optional[Dict]:
        """Try to extract a valid JSON sample from a line."""
        # Fast path: entire line is valid JSON
        try:
            obj = json.loads(line)
            if _is_valid_sample(obj):
                return obj
        except json.JSONDecodeError:
            pass

        # Fallback: extract last valid JSON object from corrupted line
        matches = _JSON_RE.findall(line)
        for candidate in reversed(matches):
            try:
                obj = json.loads(candidate)
                if _is_valid_sample(obj):
                    log.debug("JSON recuperado de linha corrompida")
                    return obj
            except json.JSONDecodeError:
                continue
        return None

    def _run(self) -> None:
        if not self._open_port():
            return

        while not self._stop_event.is_set():
            try:
                raw = self._ser.readline()
            except serial.SerialException as exc:
                msg = f"Erro de leitura serial: {exc}"
                log.error(msg)
                if self.on_error:
                    self.on_error(msg)
                break

            if not raw:
                continue  # timeout on readline — normal

            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue

            # Always emit the raw line
            if self.on_raw_line:
                self.on_raw_line(line)

            sample = self._parse_line(line)

            if sample is None:
                if self.on_bad_line:
                    self.on_bad_line(line)
                continue

            if self.on_sample:
                self.on_sample(sample)

        self._close_port()
