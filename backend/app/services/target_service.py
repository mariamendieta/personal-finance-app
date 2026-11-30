"""Drift of the current allocation from a target mix you define.

The targets are the household's own decision (set with an advisor); this module
only measures against them. It reads ``target_allocation.json`` from the data
directory and, if the file is missing, reports ``configured: false`` rather than
assuming any numbers.

File format::

    {
      "as_of": "2027-01-15",
      "source": "who agreed it and where it is written down",
      "band_points": 5,                       # drift tolerance in percentage points (default 5)
      "exclude": ["Cash"],                    # categories left out of the percentages (optional)
      "groups": {"Equity": ["US Equity", "International Equity"],
                 "Bonds": ["Fixed Income"]},  # optional: combine categories into groups
      "targets": {"Equity": <percent>, "Bonds": <percent>}  # keys are group names or categories
    }
"""

from __future__ import annotations

import json

from ..config import DATA_DIR
from . import positions_service

DEFAULT_BAND = 5.0


def _read_config() -> dict:
    path = DATA_DIR / "target_allocation.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def compute_drift(values_by_category: dict[str, float], cfg: dict) -> dict:
    """Pure calculation, unit-tested: current vs target by group."""
    exclude = set(cfg.get("exclude", []))
    groups = cfg.get("groups", {})
    cat_to_group = {c: g for g, cats in groups.items() for c in cats}
    targets = {k: float(v) for k, v in cfg.get("targets", {}).items()}
    band = float(cfg.get("band_points", DEFAULT_BAND))

    by_group: dict[str, float] = {}
    for cat, val in values_by_category.items():
        if cat in exclude:
            continue
        key = cat_to_group.get(cat, cat)
        by_group[key] = by_group.get(key, 0.0) + val
    total = sum(by_group.values())

    rows = []
    for name in sorted(set(by_group) | set(targets), key=lambda n: -by_group.get(n, 0.0)):
        value = by_group.get(name, 0.0)
        pct = value / total * 100 if total else 0.0
        target = targets.get(name)
        drift = None if target is None else pct - target
        if target is None:
            status = "no target"
        elif abs(drift) <= band:
            status = "within band"
        else:
            status = "over" if drift > 0 else "under"
        rows.append({
            "group": name, "value": value, "pct": round(pct, 2), "target_pct": target,
            "drift_points": None if drift is None else round(drift, 2),
            "value_vs_target": None if target is None else value - target / 100 * total,
            "status": status,
        })

    warnings = []
    target_sum = sum(targets.values())
    if targets and abs(target_sum - 100) > 0.01:
        warnings.append(f"Targets add up to {target_sum:g}%, not 100%.")
    return {"total": total, "band_points": band, "rows": rows, "warnings": warnings}


def get_drift(snapshot: str) -> dict:
    cfg = _read_config()
    if not cfg.get("targets"):
        return {"configured": False, "snapshot": snapshot}
    df = positions_service.load_positions(snapshot)
    by_cat = df.groupby("position_category")["value"].sum().to_dict() if not df.empty else {}
    out = compute_drift({k: float(v) for k, v in by_cat.items()}, cfg)
    out.update({"configured": True, "snapshot": snapshot, "as_of": cfg.get("as_of"),
                "source": cfg.get("source", ""), "excluded": sorted(cfg.get("exclude", []))})
    return out
