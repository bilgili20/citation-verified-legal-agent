"""Load configs/base.yaml merged with a variant file."""
from pathlib import Path

import yaml


def _merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_config(variant: str, base: str = "configs/base.yaml", overrides: dict | None = None) -> dict:
    cfg = yaml.safe_load(Path(base).read_text())
    var = yaml.safe_load(Path(f"configs/variants/{variant.lower()}.yaml").read_text())
    cfg = _merge(cfg, var)
    return _merge(cfg, overrides or {})
