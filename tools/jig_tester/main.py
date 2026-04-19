#!/usr/bin/env python3
"""THW JIG Tester — ponto de entrada."""

import json
import logging
import os
import sys

# Garante que imports relativos (core.*, ui.*) funcionem tanto no dev
# quanto empacotados com PyInstaller.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# Quando executado como .exe (PyInstaller --onefile), os arquivos externos
# (config.json, Gravar/) devem estar ao lado do executável, não dentro do
# _MEIPASS temporário. Usamos EXE_DIR para resolver caminhos de dados.
if getattr(sys, "frozen", False):
    EXE_DIR = os.path.dirname(sys.executable)
else:
    EXE_DIR = BASE_DIR

from core.orchestrator import Orchestrator  # noqa: E402
from ui.ui import JigTesterUI              # noqa: E402

CONFIG_PATH = os.path.join(EXE_DIR, "config", "config.json")

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("main")


def load_config() -> dict:
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
        log.info("Configuração carregada de %s", CONFIG_PATH)
        return cfg
    except FileNotFoundError:
        log.error("Arquivo de configuração não encontrado: %s", CONFIG_PATH)
        sys.exit(1)
    except json.JSONDecodeError as exc:
        log.error("Erro ao parsear config.json: %s", exc)
        sys.exit(1)


def main() -> None:
    config = load_config()
    # Inject exe_dir so flash commands resolve paths relative to the .exe
    config["exe_dir"] = EXE_DIR
    orch = Orchestrator(config)
    app = JigTesterUI(orch)
    app.run()


if __name__ == "__main__":
    main()
