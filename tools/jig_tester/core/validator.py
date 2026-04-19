"""Validator — valida amostras JSON contra limites configurados."""

import logging
from typing import Dict, List, Tuple

log = logging.getLogger(__name__)

# Chaves do JSON → (campo_min no config, campo_max no config, unidade)
_CHECKS: List[Tuple[str, str, str, str]] = [
    ("tensao",   "tensao_min",      "tensao_max",      "V"),
    ("corrente", "corrente_min",    "corrente_max",     "mA"),
    ("temp",     "temperatura_min", "temperatura_max",  "°C"),
    ("umi",      "umidade_min",     "umidade_max",      "%"),
]


def validate_sample_basic(sample: Dict) -> Tuple[bool, List[str]]:
    """Quick sanity check on a single sample.

    Returns (ok, reasons).  Used for early-fail detection.
    """
    reasons: List[str] = []

    if not sample.get("valid", False):
        reasons.append("valid=false: sem comunicação THW")

    if sample.get("status") is None:
        reasons.append("status=null: tensão/corrente zerados")

    return len(reasons) == 0, reasons


def validate_averages(averages: Dict[str, float], config: Dict) -> Tuple[bool, List[str]]:
    """Check averaged values against configured limits.

    Returns (passed, reasons).
    """
    reasons: List[str] = []

    for key, cfg_min, cfg_max, unit in _CHECKS:
        value = averages.get(key)
        lo = config.get(cfg_min)
        hi = config.get(cfg_max)

        if value is None:
            reasons.append(f"{key}: sem dados")
            continue
        if lo is not None and value < lo:
            reasons.append(f"{key}={value:.2f}{unit} < min({lo})")
        if hi is not None and value > hi:
            reasons.append(f"{key}={value:.2f}{unit} > max({hi})")

    passed = len(reasons) == 0
    return passed, reasons
