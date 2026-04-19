"""Flasher — executa os comandos de gravação do THW via commander.exe."""

import glob
import logging
import os
import platform
import subprocess
import time
from threading import Event
from typing import Callable, List, Optional

log = logging.getLogger(__name__)


def _unblock_windows_files(directory: str) -> None:
    """Remove Zone.Identifier streams that Windows adds to files from external
    sources (pendrive, downloads). This prevents 'This app can't run on your
    PC' errors."""
    if platform.system() != "Windows":
        return
    try:
        # Single PowerShell command to unblock all exe/dll recursively — hidden window
        ps_cmd = (
            f"Get-ChildItem -Path '{directory}' -Recurse "
            f"-Include *.exe,*.dll | Unblock-File"
        )
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0  # SW_HIDE

        subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden",
             "-Command", ps_cmd],
            capture_output=True, timeout=15,
            startupinfo=startupinfo,
        )
        log.info("Arquivos desbloqueados em %s", directory)
    except Exception as exc:
        log.warning("Falha ao desbloquear arquivos: %s", exc)


def _resolve_command(cmd: str, cwd: str) -> str:
    """Resolve relative paths in the command to absolute paths based on cwd."""
    parts = cmd.split()
    if not parts:
        return cmd

    exe_path = parts[0]
    # If the exe path is relative (starts with .\ or ./ or no drive letter)
    if exe_path.startswith(".\\") or exe_path.startswith("./"):
        abs_exe = os.path.normpath(os.path.join(cwd, exe_path))
        parts[0] = abs_exe
    elif not os.path.isabs(exe_path):
        abs_exe = os.path.normpath(os.path.join(cwd, exe_path))
        if os.path.exists(abs_exe):
            parts[0] = abs_exe

    # Also resolve any .hex/.bin file arguments that are relative paths
    for i in range(1, len(parts)):
        arg = parts[i]
        if arg.startswith(".\\") or arg.startswith("./"):
            parts[i] = os.path.normpath(os.path.join(cwd, arg))
        elif not arg.startswith("-") and not arg.startswith("/") and ("." in arg):
            candidate = os.path.normpath(os.path.join(cwd, arg))
            if os.path.exists(candidate):
                parts[i] = candidate

    return " ".join(parts)


def flash(
    commands: List[str],
    on_step: Optional[Callable[[int, int, str], None]] = None,
    cancel_event: Optional[Event] = None,
    cwd: Optional[str] = None,
) -> bool:
    """Run each flash command in sequence.

    Parameters
    ----------
    commands : list[str]
        Shell commands (e.g. commander.exe …) to execute in order.
    on_step : callable, optional
        ``on_step(current, total, description)`` called before each command.
    cwd : str, optional
        Working directory for command execution.

    Returns
    -------
    bool
        ``True`` if every command exited with code 0.
    """
    if not cwd:
        cwd = os.getcwd()

    # On Windows, unblock files that may have Zone.Identifier restriction
    gravar_dir = os.path.join(cwd, "Gravar")
    if os.path.isdir(gravar_dir):
        _unblock_windows_files(gravar_dir)

    total = len(commands)
    for idx, cmd in enumerate(commands, start=1):
        if cancel_event and cancel_event.is_set():
            log.info("Gravação cancelada pelo usuário")
            return False

        # Resolve relative paths to absolute
        resolved_cmd = _resolve_command(cmd, cwd)

        desc = cmd.split()[-1] if cmd.strip() else cmd
        if on_step:
            on_step(idx, total, desc)
        log.info("Flash [%d/%d]: %s", idx, total, resolved_cmd)

        try:
            # On Windows, hide the console window for subprocess
            kwargs = {}
            if platform.system() == "Windows":
                si = subprocess.STARTUPINFO()
                si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                si.wShowWindow = 0  # SW_HIDE
                kwargs["startupinfo"] = si

            proc = subprocess.Popen(
                resolved_cmd,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=cwd,
                **kwargs,
            )
            start = time.monotonic()
            while proc.poll() is None:
                if cancel_event and cancel_event.is_set():
                    proc.kill()
                    proc.wait(timeout=5)
                    log.info("Comando de gravação interrompido: %s", cmd)
                    return False
                if time.monotonic() - start > 60:
                    proc.kill()
                    proc.wait(timeout=5)
                    log.error("Flash command timed out: %s", cmd)
                    return False
                time.sleep(0.1)
        except FileNotFoundError:
            log.error("Executável não encontrado: %s", resolved_cmd)
            return False
        except OSError as exc:
            err_msg = str(exc)
            if "WinError 216" in err_msg or "not a valid Win32" in err_msg:
                log.error(
                    "commander.exe bloqueado pelo Windows. "
                    "Clique com botão direito no commander.exe → Propriedades → Desbloquear"
                )
            else:
                log.error("Erro ao executar comando: %s — %s", resolved_cmd, exc)
            return False

        if proc.returncode != 0:
            stderr = proc.stderr.read().strip() if proc.stderr else ""
            log.error(
                "Flash command failed (rc=%d): %s\nstderr: %s",
                proc.returncode,
                cmd,
                stderr,
            )
            return False

        log.info("Flash [%d/%d] OK", idx, total)

    return True
