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
import os
import tempfile
from datetime import date

from ..config import DATA_DIR
from . import positions_service

DEFAULT_BAND = 5.0
ACCOUNT_TYPE_ORDER = ["Taxable", "Roth IRA", "Traditional IRA", "401k"]


def _read_config() -> dict:
    path = DATA_DIR / "target_allocation.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def compute_drift(values_by_category: dict[str, float], cfg: dict,
                  values_by_type: dict[str, dict[str, float]] | None = None) -> dict:
    """Pure calculation, unit-tested: current vs target by group.

    values_by_type (optional): {account type: {category: value}}, used to show each
    group's dollars split by account type (Taxable, Roth IRA, ...). It does not
    change the percentages or drift.
    """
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

    # Dollars per group per account type (same grouping and exclusions as above).
    by_type: dict[str, dict[str, float]] = {}
    for acct_type, cats in (values_by_type or {}).items():
        for cat, val in cats.items():
            if cat in exclude:
                continue
            g = cat_to_group.get(cat, cat)
            by_type.setdefault(g, {})
            by_type[g][acct_type] = by_type[g].get(acct_type, 0.0) + val
    type_totals: dict[str, float] = {}
    for per in by_type.values():
        for t, v in per.items():
            type_totals[t] = type_totals.get(t, 0.0) + v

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
            "by_account_type": by_type.get(name, {}),
            "status": status,
        })

    warnings = []
    target_sum = sum(targets.values())
    if targets and abs(target_sum - 100) > 0.01:
        warnings.append(f"Targets add up to {target_sum:g}%, not 100%.")
    return {"total": total, "band_points": band, "rows": rows, "warnings": warnings,
            "account_types": [t for t in ACCOUNT_TYPE_ORDER if t in type_totals]
            + sorted(t for t in type_totals if t not in ACCOUNT_TYPE_ORDER),
            "totals_by_account_type": type_totals}


def get_drift(snapshot: str) -> dict:
    cfg = _read_config()
    if not cfg.get("targets"):
        return {"configured": False, "snapshot": snapshot}
    df = positions_service.load_positions(snapshot)
    by_cat = df.groupby("position_category")["value"].sum().to_dict() if not df.empty else {}
    by_type: dict[str, dict[str, float]] = {}
    if not df.empty:
        for (acct_type, cat), val in df.groupby(["account_type", "position_category"])["value"].sum().items():
            by_type.setdefault(acct_type, {})[cat] = float(val)
    out = compute_drift({k: float(v) for k, v in by_cat.items()}, cfg, by_type)
    out.update({"configured": True, "snapshot": snapshot, "as_of": cfg.get("as_of"),
                "source": cfg.get("source", ""), "excluded": sorted(cfg.get("exclude", []))})
    return out


# ── Saving the target (used by the editor on the Investments tab) ──────────

TARGET_FILE = "target_allocation.json"


def read_target() -> dict | None:
    cfg = _read_config()
    return cfg or None


def validate_target(cfg: dict) -> list[str]:
    """Human-readable problems with a target definition (empty list = valid)."""
    known = set(positions_service.CATEGORIES)
    errors: list[str] = []

    try:
        date.fromisoformat(str(cfg.get("as_of", ""))[:10])
    except ValueError:
        errors.append("Enter the date the target was agreed (YYYY-MM-DD).")
    if not str(cfg.get("source", "")).strip():
        errors.append("Say who agreed the target and where it is written down.")

    band = cfg.get("band_points", DEFAULT_BAND)
    if not isinstance(band, (int, float)) or not 0 <= band <= 50:
        errors.append("The tolerance band must be between 0 and 50 percentage points.")

    exclude = cfg.get("exclude", [])
    for c in exclude:
        if c not in known:
            errors.append(f"Unknown category in the left-out list: {c}.")

    seen: dict[str, str] = {}
    for group, cats in cfg.get("groups", {}).items():
        if not str(group).strip():
            errors.append("A group needs a name.")
        for c in cats:
            if c not in known:
                errors.append(f"Unknown category in group {group}: {c}.")
            elif c in seen:
                errors.append(f"{c} is in two groups ({seen[c]} and {group}).")
            else:
                seen[c] = group
            if c in exclude:
                errors.append(f"{c} is both left out and in group {group}.")

    targets = cfg.get("targets", {})
    if not targets:
        errors.append("Enter at least one target.")
    allowed = set(cfg.get("groups", {})) | (known - set(seen) - set(exclude))
    for name, val in targets.items():
        if name not in allowed:
            errors.append(f"There is a target for {name}, which is not a group or an included category.")
        if not isinstance(val, (int, float)) or val < 0 or val > 100:
            errors.append(f"The target for {name} must be between 0 and 100.")
    total = sum(v for v in targets.values() if isinstance(v, (int, float)))
    if targets and abs(total - 100) > 0.01:
        errors.append(f"Targets add up to {total:g}%; they must add up to 100%.")
    return errors


def save_target(cfg: dict) -> dict:
    """Validate and write the target file. Raises ValueError(list of messages)."""
    errors = validate_target(cfg)
    if errors:
        raise ValueError(errors)
    clean = {
        "as_of": str(cfg["as_of"])[:10],
        "source": str(cfg["source"]).strip(),
        "band_points": float(cfg.get("band_points", DEFAULT_BAND)),
        "exclude": list(cfg.get("exclude", [])),
        "groups": {g: list(c) for g, c in cfg.get("groups", {}).items() if c},
        "targets": {k: float(v) for k, v in cfg["targets"].items()},
    }
    # Write to a temp file in the same folder, then replace, so a crash never leaves a half file.
    fd, tmp = tempfile.mkstemp(dir=DATA_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(clean, f, indent=2)
            f.write("\n")
        os.replace(tmp, DATA_DIR / TARGET_FILE)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return clean


def delete_target() -> bool:
    path = DATA_DIR / TARGET_FILE
    existed = path.exists()
    path.unlink(missing_ok=True)
    return existed
