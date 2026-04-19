"""Interface gráfica do JIG Tester — Tkinter."""

import tkinter as tk
from tkinter import scrolledtext
from typing import Dict, List, Optional

import serial.tools.list_ports

from core.orchestrator import Orchestrator, TestResult, State

# ── Cores ───────────────────────────────────────────────────────────
COLOR_BG        = "#121212"
COLOR_BG_LIGHT  = "#1e1e1e"
COLOR_FG        = "#e0e0e0"
COLOR_GREEN     = "#00e676"
COLOR_RED       = "#ff1744"
COLOR_YELLOW    = "#ffffff"
COLOR_ORANGE    = "#ff9100"
COLOR_GRAY      = "#607d8b"
COLOR_CYAN      = "#ffffff"
COLOR_BTN_BG    = "#2d2d2d"
COLOR_BTN_HOVER = "#3d3d3d"
COLOR_LOG_BG    = "#0a0a0a"
COLOR_BORDER    = "#333333"
COLOR_ACCENT    = "#00e676"

# ── Log tag colors ──────────────────────────────────────────────────
TAG_COLORS = {
    "ok":       "#00e676",   # green  — valid readings
    "warn":     "#ffffff",   # white — warnings
    "error":    "#ff1744",   # red    — errors / failures
    "info":     "#ffffff",   # white  — status messages
    "data":     "#ffffff",   # white  — raw data lines (JSON)
    "result_p": "#00e676",   # green  — APROVADO
    "result_f": "#ff1744",   # red    — REPROVADO
    "comm":     "#ffffff",   # white — comm errors
    "dim":      "#ffffff",   # white  — sync / low-priority
}

FONT_TITLE     = ("Segoe UI", 20, "bold")
FONT_SUBTITLE  = ("Segoe UI", 10)
FONT_STATUS    = ("Segoe UI", 13)
FONT_RESULT    = ("Segoe UI", 44, "bold")
FONT_BTN       = ("Segoe UI", 13, "bold")
FONT_BTN_SM    = ("Segoe UI", 10)
FONT_LOG       = ("Consolas", 10)
FONT_TABLE_HDR = ("Segoe UI", 11)
FONT_TABLE_VAL = ("Consolas", 14, "bold")
FONT_COUNTDOWN = ("Consolas", 22, "bold")
FONT_AVG       = ("Consolas", 11)


class JigTesterUI:
    """Main application window."""

    def __init__(self, orchestrator: Orchestrator):
        self.orch = orchestrator

        # Wire orchestrator callbacks
        self.orch.on_flash_step = self._cb_flash_step
        self.orch.on_flash_done = self._cb_flash_done
        self.orch.on_sample = self._cb_sample
        self.orch.on_test_done = self._cb_test_done
        self.orch.on_log = self._cb_log
        self.orch.on_countdown = self._cb_countdown
        self.orch.on_connected = self._cb_connected
        self.orch.on_comm_lost = self._cb_comm_lost
        self.orch.on_raw_line = self._cb_raw_line

        self._build_window()
        # When True, incoming logs are ignored (used after Reset)
        self._ignore_logs = False

    # ── Build ───────────────────────────────────────────────────────

    def _build_window(self) -> None:
        self.root = tk.Tk()
        self.root.title("THW JIG Tester")
        self.root.configure(bg=COLOR_BG)
        self.root.geometry("940x820")
        self.root.minsize(740, 680)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # ── Header ──────────────────────────────────────────────────
        header = tk.Frame(self.root, bg=COLOR_BG_LIGHT, pady=10)
        header.pack(fill=tk.X)

        tk.Label(
            header, text="THW JIG Tester", font=FONT_TITLE,
            bg=COLOR_BG_LIGHT, fg=COLOR_FG,
        ).pack()
        tk.Label(
            header, text="KHOMP", font=("Segoe UI", 12, "bold"),
            bg=COLOR_BG_LIGHT, fg=COLOR_ACCENT,
        ).pack()

        # ── Separator ──────────────────────────────────────────────
        tk.Frame(self.root, bg=COLOR_ACCENT, height=2).pack(fill=tk.X)

        # ── Port selector + Connect ─────────────────────────────────
        port_frame = tk.Frame(self.root, bg=COLOR_BG, pady=8)
        port_frame.pack(fill=tk.X, padx=20)

        left = tk.Frame(port_frame, bg=COLOR_BG)
        left.pack(side=tk.LEFT)

        tk.Label(
            left, text="Porta:", font=FONT_STATUS,
            bg=COLOR_BG, fg=COLOR_FG,
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.port_var = tk.StringVar(
            value=self.orch.config.get("porta_serial", "")
        )
        self.lbl_port = tk.Label(
            left, textvariable=self.port_var, font=FONT_STATUS,
            bg=COLOR_BTN_BG, fg=COLOR_CYAN, width=18, anchor="w",
            padx=8, pady=2, relief="flat",
        )
        self.lbl_port.pack(side=tk.LEFT, padx=4)

        self.btn_select_port = tk.Button(
            left, text="Selecionar", font=FONT_BTN_SM,
            bg=COLOR_BTN_BG, fg=COLOR_FG, activebackground=COLOR_BTN_HOVER,
            activeforeground=COLOR_FG, relief="flat", cursor="hand2",
            command=self._on_select_port,
        )
        self.btn_select_port.pack(side=tk.LEFT, padx=4)

        tk.Label(
            left, text="Baud:", font=FONT_BTN_SM,
            bg=COLOR_BG, fg=COLOR_FG,
        ).pack(side=tk.LEFT, padx=(14, 4))

        self.baud_var = tk.StringVar(
            value=str(self.orch.config.get("baudrate", 115200))
        )
        self.baud_menu = tk.OptionMenu(
            left, self.baud_var, "115200", "921600",
            command=self._on_baud_changed,
        )
        self.baud_menu.config(
            font=FONT_BTN_SM, bg=COLOR_BTN_BG, fg=COLOR_FG,
            activebackground=COLOR_BTN_HOVER, activeforeground=COLOR_FG,
            highlightthickness=0, relief="flat", width=8, cursor="hand2",
        )
        self.baud_menu["menu"].config(
            bg=COLOR_BTN_BG, fg=COLOR_FG, activebackground=COLOR_BTN_HOVER,
            activeforeground=COLOR_FG, font=FONT_BTN_SM,
        )
        self.baud_menu.pack(side=tk.LEFT, padx=4)

        self.btn_connect = tk.Button(
            left, text=" Conectar ", font=("Segoe UI", 11, "bold"),
            bg="#1b5e20", fg=COLOR_FG, activebackground=COLOR_GREEN,
            activeforeground="#000", relief="flat", cursor="hand2",
            command=self._on_connect,
        )
        self.btn_connect.pack(side=tk.LEFT, padx=(12, 0))

        # ── Connection status ───────────────────────────────────────
        self.lbl_conn_status = tk.Label(
            self.root, text="● Desconectado", font=FONT_STATUS,
            bg=COLOR_BG, fg=COLOR_GRAY,
        )
        self.lbl_conn_status.pack(pady=(4, 2))

        # ── Separator ──────────────────────────────────────────────
        tk.Frame(self.root, bg=COLOR_BORDER, height=1).pack(fill=tk.X, padx=20, pady=4)

        # ── Buttons frame ──────────────────────────────────────────
        btn_frame = tk.Frame(self.root, bg=COLOR_BG)
        btn_frame.pack(pady=6)

        self.btn_flash = tk.Button(
            btn_frame, text="  GRAVAR  ", font=FONT_BTN, width=14,
            bg=COLOR_BTN_BG, fg=COLOR_FG, activebackground=COLOR_BTN_HOVER,
            activeforeground=COLOR_FG, relief="flat", cursor="hand2",
            command=self._on_flash,
        )
        self.btn_flash.pack(side=tk.LEFT, padx=10)

        self.btn_test = tk.Button(
            btn_frame, text="  TESTAR  ", font=FONT_BTN, width=14,
            bg="#1b5e20", fg=COLOR_FG, activebackground=COLOR_GREEN,
            activeforeground="#000", relief="flat", cursor="hand2",
            command=self._on_test, state=tk.DISABLED,
        )
        self.btn_test.pack(side=tk.LEFT, padx=10)

        self.btn_cancel = tk.Button(
            btn_frame, text="  RESET  ", font=FONT_BTN, width=14,
            bg="#b71c1c", fg=COLOR_FG, activebackground=COLOR_RED,
            activeforeground="#000", relief="flat", cursor="hand2",
            command=self._on_cancel,
        )
        self.btn_cancel.pack(side=tk.LEFT, padx=10)

        # ── Status bar ─────────────────────────────────────────────
        status_frame = tk.Frame(self.root, bg=COLOR_BG)
        status_frame.pack(pady=4)

        tk.Label(
            status_frame, text="Gravação:", font=FONT_STATUS,
            bg=COLOR_BG, fg=COLOR_GRAY,
        ).grid(row=0, column=0, sticky="e", padx=(0, 4))
        self.lbl_flash_status = tk.Label(
            status_frame, text="—", font=FONT_STATUS,
            bg=COLOR_BG, fg=COLOR_GRAY,
        )
        self.lbl_flash_status.grid(row=0, column=1, sticky="w")

        tk.Label(
            status_frame, text="Teste:", font=FONT_STATUS,
            bg=COLOR_BG, fg=COLOR_GRAY,
        ).grid(row=0, column=2, sticky="e", padx=(24, 4))
        self.lbl_test_status = tk.Label(
            status_frame, text="—", font=FONT_STATUS,
            bg=COLOR_BG, fg=COLOR_GRAY,
        )
        self.lbl_test_status.grid(row=0, column=3, sticky="w")

        # ── Countdown timer ────────────────────────────────────────
        self.lbl_countdown = tk.Label(
            self.root, text="", font=FONT_COUNTDOWN,
            bg=COLOR_BG, fg=COLOR_GRAY,
        )
        self.lbl_countdown.pack(pady=(2, 0))

        # ── Live readings table ────────────────────────────────────
        table_frame = tk.LabelFrame(
            self.root, text="  Leitura Atual  ", font=FONT_STATUS,
            bg=COLOR_BG_LIGHT, fg=COLOR_CYAN, bd=1,
            relief="groove", labelanchor="n",
        )
        table_frame.pack(padx=24, pady=8, fill=tk.X)

        self._reading_vars: Dict[str, tk.StringVar] = {}
        self._reading_labels: Dict[str, tk.Label] = {}
        headers = [
            ("Tensão (V)", "tensao"),
            ("Corrente (mA)", "corrente"),
            ("Temp (°C)", "temp"),
            ("Umidade (%)", "umi"),
        ]

        inner = tk.Frame(table_frame, bg=COLOR_BG_LIGHT)
        inner.pack(pady=6)

        for col, (label, key) in enumerate(headers):
            cell = tk.Frame(inner, bg=COLOR_BG_LIGHT)
            cell.grid(row=0, column=col, padx=18)
            tk.Label(
                cell, text=label, font=FONT_TABLE_HDR,
                bg=COLOR_BG_LIGHT, fg=COLOR_GRAY,
            ).pack()
            var = tk.StringVar(value="—")
            self._reading_vars[key] = var
            lbl = tk.Label(
                cell, textvariable=var, font=FONT_TABLE_VAL,
                bg=COLOR_BG_LIGHT, fg=COLOR_FG, width=8,
            )
            lbl.pack(pady=(2, 4))
            self._reading_labels[key] = lbl

        # ── Result banner ──────────────────────────────────────────
        self.lbl_result = tk.Label(
            self.root, text="", font=FONT_RESULT,
            bg=COLOR_BG, fg=COLOR_BG,
        )
        self.lbl_result.pack(pady=(4, 0))

        # ── Result details frame ───────────────────────────────────
        self.result_frame = tk.LabelFrame(
            self.root, text="  Resultado Final  ", font=FONT_STATUS,
            bg=COLOR_BG_LIGHT, fg=COLOR_CYAN, bd=1,
            relief="groove", labelanchor="n",
        )

        self.lbl_result_avg = tk.Label(
            self.result_frame, text="", font=FONT_AVG,
            bg=COLOR_BG_LIGHT, fg=COLOR_FG, anchor="w", justify=tk.LEFT,
        )
        self.lbl_result_avg.pack(padx=16, pady=(6, 2), fill=tk.X)

        self.lbl_result_reason = tk.Label(
            self.result_frame, text="", font=FONT_AVG,
            bg=COLOR_BG_LIGHT, fg=COLOR_GRAY, anchor="w", justify=tk.LEFT,
        )
        self.lbl_result_reason.pack(padx=16, pady=(0, 8), fill=tk.X)

        # ── Log area ───────────────────────────────────────────────
        self.log_frame = tk.LabelFrame(
            self.root, text="  Log  ", font=FONT_STATUS,
            bg=COLOR_LOG_BG, fg=COLOR_GRAY, bd=1,
            relief="groove", labelanchor="n",
        )
        self.log_frame.pack(padx=24, pady=(4, 16), fill=tk.BOTH, expand=True)

        self.log_area = scrolledtext.ScrolledText(
            self.log_frame, height=8, font=FONT_LOG,
            bg=COLOR_LOG_BG, fg=COLOR_FG,
            insertbackground=COLOR_FG, state=tk.DISABLED,
            relief="flat", bd=0, padx=8, pady=4,
        )
        self.log_area.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        # Configure log tag colors
        for tag, color in TAG_COLORS.items():
            self.log_area.tag_config(tag, foreground=color)

    # ── Button handlers ─────────────────────────────────────────────

    def _on_connect(self) -> None:
        self.btn_connect.config(state=tk.DISABLED)
        self.baud_menu.config(state=tk.DISABLED)
        self.lbl_conn_status.config(text="● Conectando…", fg=COLOR_YELLOW)
        self.orch.connect()

    def _on_flash(self) -> None:
        self.btn_flash.config(state=tk.DISABLED)
        self.btn_test.config(state=tk.DISABLED)
        self.lbl_flash_status.config(text="…", fg=COLOR_YELLOW)
        self.lbl_test_status.config(text="—", fg=COLOR_GRAY)
        self._hide_result()
        self.orch.start_flash()

    def _on_test(self) -> None:
        if self.orch.state != State.CONNECTED:
            return
        self.btn_test.config(state=tk.DISABLED)
        self.btn_flash.config(state=tk.DISABLED)
        self.lbl_test_status.config(text="…", fg=COLOR_YELLOW)
        self._hide_result()
        self._clear_readings()
        self.orch.start_test()

    def _on_cancel(self) -> None:
        # Full reset: stop comms, clear UI and show only the reset message.
        self._ignore_logs = True
        self.orch.cancel()

        port = self.orch.config.get("porta_serial", "")
        self.lbl_conn_status.config(text=f"● Desconectado ({port})", fg=COLOR_GRAY)
        self.lbl_flash_status.config(text="—", fg=COLOR_GRAY)
        self.lbl_test_status.config(text="—", fg=COLOR_GRAY)
        self.lbl_countdown.config(text="")
        self.lbl_result.config(text="", fg=COLOR_BG)
        self._hide_result()
        self._clear_readings()
        # clear everything then show only the reset message
        self._clear_log()
        self._append_log_direct("Reset completo", tag="info")

        # Re-enable normal log delivery after showing the reset message
        self._ignore_logs = False

        self.btn_connect.config(state=tk.NORMAL)
        self.btn_flash.config(state=tk.NORMAL)
        self.btn_test.config(state=tk.DISABLED)
        self.btn_select_port.config(state=tk.NORMAL)
        self.baud_menu.config(state=tk.NORMAL)

    def _on_close(self) -> None:
        self.orch.stop()
        self.root.destroy()

    # ── Orchestrator callbacks (from bg threads) ────────────────────

    def _cb_connected(self, ok: bool, info: str) -> None:
        def _update() -> None:
            port = self.orch.config.get("porta_serial", "")
            if ok:
                # Re-enable log delivery when reconnected
                self._ignore_logs = False
                self.lbl_conn_status.config(text=f"● Conectado ({port})", fg=COLOR_GREEN)
                self.btn_connect.config(state=tk.DISABLED)
                self.btn_test.config(state=tk.NORMAL)
                self.btn_select_port.config(state=tk.DISABLED)
                self.baud_menu.config(state=tk.DISABLED)
            else:
                self.lbl_conn_status.config(text=f"● Desconectado ({port})", fg=COLOR_RED)
                self.btn_connect.config(state=tk.NORMAL)
                self.baud_menu.config(state=tk.NORMAL)
                self.btn_test.config(state=tk.DISABLED)
                self._clear_readings()
        self.root.after(0, _update)

    def _cb_comm_lost(self) -> None:
        def _update() -> None:
            port = self.orch.config.get("porta_serial", "")
            self.lbl_conn_status.config(text=f"● Desconectado ({port})", fg=COLOR_RED)
            self.btn_test.config(state=tk.DISABLED)
            self.btn_flash.config(state=tk.NORMAL)
            self.btn_connect.config(state=tk.NORMAL)
            self.btn_select_port.config(state=tk.NORMAL)
            self.baud_menu.config(state=tk.NORMAL)
            self._clear_readings()
        self.root.after(0, _update)

    def _cb_flash_step(self, cur: int, total: int, desc: str) -> None:
        self.root.after(0, lambda: self.lbl_flash_status.config(
            text="…", fg=COLOR_YELLOW,
        ))

    def _cb_flash_done(self, ok: bool) -> None:
        def _update() -> None:
            if ok:
                self.lbl_flash_status.config(text="OK", fg=COLOR_GREEN)
            else:
                self.lbl_flash_status.config(text="ERRO", fg=COLOR_RED)
            self.btn_flash.config(state=tk.NORMAL)
            if self.orch.state == State.CONNECTED:
                self.btn_test.config(state=tk.NORMAL)
            else:
                self.btn_test.config(state=tk.DISABLED)
        self.root.after(0, _update)

    def _cb_sample(self, sample: Dict) -> None:
        def _update() -> None:
            # Only update Leitura Atual during TESTING
            if self.orch.state != State.TESTING:
                return
            # Determine overall OK status: `valid` must be True and `status` present
            ok = bool(sample.get("valid") is True and sample.get("status") is not None)
            color = COLOR_GREEN if ok else COLOR_RED

            for key, var in self._reading_vars.items():
                val = sample.get(key)
                if val is not None:
                    var.set(f"{val:.2f}")
                else:
                    var.set("—")

            # Update all reading label colors together
            for lbl in self._reading_labels.values():
                lbl.config(fg=color)
        self.root.after(0, _update)

    def _cb_countdown(self, remaining: int) -> None:
        def _update() -> None:
            minutes = remaining // 60
            seconds = remaining % 60
            self.lbl_countdown.config(
                text=f"{minutes:02d}:{seconds:02d}",
                fg=COLOR_RED if remaining <= 10 else COLOR_YELLOW,
            )
        self.root.after(0, _update)

    def _cb_test_done(self, result: TestResult, reasons: List[str],
                      avgs: Optional[Dict[str, float]]) -> None:
        def _update() -> None:
            self.lbl_countdown.config(text="")

            if result == TestResult.PASS:
                self.lbl_result.config(text="APROVADO", fg=COLOR_GREEN)
                self.lbl_test_status.config(text="Aprovado", fg=COLOR_GREEN)
            elif result == TestResult.CANCELLED:
                return
            elif result == TestResult.COMM_ERROR:
                self.lbl_result.config(text="ERRO", fg=COLOR_ORANGE)
                self.lbl_test_status.config(text="Erro", fg=COLOR_ORANGE)
            else:
                self.lbl_result.config(text="REPROVADO", fg=COLOR_RED)
                self.lbl_test_status.config(text="Reprovado", fg=COLOR_RED)

            if avgs:
                self.lbl_result_avg.config(
                    text=f"Média:  V={avgs.get('tensao', 0):.2f}V  "
                         f"I={avgs.get('corrente', 0):.2f}mA  "
                         f"T={avgs.get('temp', 0):.1f}°C  "
                         f"U={avgs.get('umi', 0):.1f}%"
                )
            else:
                self.lbl_result_avg.config(text="Sem dados suficientes")

            if reasons:
                self.lbl_result_reason.config(
                    text="Motivo: " + "; ".join(reasons),
                    fg=COLOR_RED if result != TestResult.PASS else COLOR_GREEN,
                )
            else:
                self.lbl_result_reason.config(
                    text="Todos os parâmetros dentro dos limites",
                    fg=COLOR_GREEN,
                )

            self.result_frame.pack(padx=24, pady=4, fill=tk.X,
                                   before=self.log_frame)

            self.btn_flash.config(state=tk.NORMAL)
            if self.orch.state == State.CONNECTED:
                self.btn_test.config(state=tk.NORMAL)
            else:
                self.btn_test.config(state=tk.DISABLED)
        self.root.after(0, _update)

    def _cb_log(self, msg: str) -> None:
        # If we're in reset state, ignore incoming logs (only the Reset message should be visible)
        if getattr(self, "_ignore_logs", False):
            return

        base_tag = self._classify_log(msg)
        def _append() -> None:
            # During a test, generic/info/dim messages were previously colored;
            # user requested yellow->white, so keep info/dim as 'info' (white).
            tag = base_tag

            self.log_area.config(state=tk.NORMAL)
            self.log_area.insert(tk.END, msg + "\n", tag)
            self.log_area.see(tk.END)
            self.log_area.config(state=tk.DISABLED)
        self.root.after(0, _append)

    def _cb_raw_line(self, line: str) -> None:
        """Raw serial line — always shows in log as bypass/diagnostic (white)."""
        if getattr(self, "_ignore_logs", False):
            return
        def _append() -> None:
            self.log_area.config(state=tk.NORMAL)
            self.log_area.insert(tk.END, line + "\n", "dim")
            self.log_area.see(tk.END)
            self.log_area.config(state=tk.DISABLED)
        self.root.after(0, _append)

    @staticmethod
    def _classify_log(msg: str) -> str:
        ml = msg.lower()
        # JSON-like data lines -> 'data'
        s = msg.strip()
        if s.startswith('{') and 'tensao' in ml:
            return 'data'
        if "reprovado" in ml or "falhou" in ml:
            return "result_f"
        if "aprovado" in ml:
            return "result_p"
        if "erro" in ml or "error" in ml or "falha" in ml:
            return "error"
        if "timeout" in ml or "comunicação perdida" in ml:
            return "comm"
        if "[sync]" in ml:
            return "dim"
        if "[sem thw]" in ml or "[sem adc]" in ml:
            return "warn"
        if "conectado" in ml or "iniciado" in ml or "finalizado" in ml or "reset" in ml:
            return "info"
        if "[ok] [ok]" in ml:
            return "ok"
        return "dim"

    # ── Helpers ─────────────────────────────────────────────────────

    def _on_baud_changed(self, value: str) -> None:
        try:
            self.orch.config["baudrate"] = int(value)
        except ValueError:
            pass

    def _on_select_port(self) -> None:
        ports = list(serial.tools.list_ports.comports())

        dialog = tk.Toplevel(self.root)
        dialog.title("Selecionar Porta Serial")
        dialog.configure(bg=COLOR_BG)
        dialog.geometry("520x370")
        dialog.transient(self.root)
        dialog.grab_set()

        tk.Label(
            dialog, text="Portas disponíveis:", font=FONT_STATUS,
            bg=COLOR_BG, fg=COLOR_FG,
        ).pack(pady=(12, 6))

        list_frame = tk.Frame(dialog, bg=COLOR_BG)
        list_frame.pack(padx=20, pady=6, fill=tk.BOTH, expand=True)

        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        listbox = tk.Listbox(
            list_frame, font=FONT_LOG,
            bg=COLOR_LOG_BG, fg=COLOR_FG,
            selectbackground=COLOR_BTN_HOVER, selectforeground=COLOR_FG,
            height=8, yscrollcommand=scrollbar.set, relief="flat",
        )
        listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=listbox.yview)

        def populate(port_list: list) -> None:
            listbox.delete(0, tk.END)
            for p in port_list:
                listbox.insert(tk.END, f"  {p.device}  —  {p.description}")
            if not port_list:
                listbox.insert(tk.END, "  (nenhuma porta encontrada)")

        populate(ports)

        def refresh() -> None:
            nonlocal ports
            ports = list(serial.tools.list_ports.comports())
            populate(ports)

        def select() -> None:
            sel = listbox.curselection()
            if sel and ports:
                port_device = ports[sel[0]].device
                self.port_var.set(port_device)
                self.orch.config["porta_serial"] = port_device
            dialog.destroy()

        btn_frame = tk.Frame(dialog, bg=COLOR_BG)
        btn_frame.pack(pady=10)

        tk.Button(
            btn_frame, text="Selecionar", font=FONT_BTN, width=12,
            bg=COLOR_BTN_BG, fg=COLOR_FG, activebackground=COLOR_BTN_HOVER,
            activeforeground=COLOR_FG, relief="flat", cursor="hand2",
            command=select,
        ).pack(side=tk.LEFT, padx=8)

        tk.Button(
            btn_frame, text="Atualizar", font=FONT_BTN_SM, width=10,
            bg=COLOR_BTN_BG, fg=COLOR_FG, activebackground=COLOR_BTN_HOVER,
            activeforeground=COLOR_FG, relief="flat", cursor="hand2",
            command=refresh,
        ).pack(side=tk.LEFT, padx=8)

        tk.Button(
            btn_frame, text="Fechar", font=FONT_BTN_SM, width=10,
            bg=COLOR_BTN_BG, fg=COLOR_FG, activebackground=COLOR_BTN_HOVER,
            activeforeground=COLOR_FG, relief="flat", cursor="hand2",
            command=dialog.destroy,
        ).pack(side=tk.LEFT, padx=8)

    def _clear_readings(self) -> None:
        for var in self._reading_vars.values():
            var.set("—")
        for lbl in self._reading_labels.values():
            lbl.config(fg=COLOR_FG)

    def _clear_log(self) -> None:
        self.log_area.config(state=tk.NORMAL)
        self.log_area.delete("1.0", tk.END)
        self.log_area.config(state=tk.DISABLED)

    def _append_log_direct(self, msg: str, tag: str = "info") -> None:
        """Insert a single log message immediately (used for Reset display)."""
        self.log_area.config(state=tk.NORMAL)
        self.log_area.insert(tk.END, msg + "\n", tag)
        self.log_area.see(tk.END)
        self.log_area.config(state=tk.DISABLED)

    def _hide_result(self) -> None:
        self.result_frame.pack_forget()
        self.lbl_result.config(text="", fg=COLOR_BG)
        self.lbl_result_avg.config(text="")
        self.lbl_result_reason.config(text="")

    def run(self) -> None:
        """Enter the Tk main loop."""
        self.root.mainloop()
