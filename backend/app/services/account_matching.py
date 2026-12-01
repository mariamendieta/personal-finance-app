"""Matching accounts across snapshots.

Accounts get renamed between snapshots (e.g. an export labelled differently),
so accounts are matched on a normalized name, with optional renames from
``account_aliases.json`` in the data directory ({"old name": "new name"}).
Shared by the Returns view and the Dashboard comparison so both agree on
which accounts exist in both of two snapshots.
"""

from __future__ import annotations

import json
import re

from ..config import DATA_DIR
from . import positions_service


def normalize(name: str) -> str:
    return re.sub(r"\s+", " ", str(name).strip().lower())


def aliases() -> dict[str, str]:
    """Optional account renames across snapshots: {"old name": "new name"}."""
    path = DATA_DIR / "account_aliases.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return {normalize(k): normalize(v) for k, v in data.items()}


def key(name: str, aliases: dict[str, str]) -> str:
    n = normalize(name)
    return aliases.get(n, n)


def account_values(snapshot: str, aliases: dict[str, str]) -> dict[str, dict]:
    df = positions_service.load_positions(snapshot)
    out: dict[str, dict] = {}
    if df.empty:
        return out
    for account, grp in df.groupby("account"):
        out[key(account, aliases)] = {
            "name": account,
            "label": grp["account_label"].iloc[0],
            "institution": grp["institution"].iloc[0],
            "owner": grp["owner"].iloc[0],
            "account_type": grp["account_type"].iloc[0],
            "bucket": grp["tax_bucket"].iloc[0],
            "value": float(grp["value"].sum()),
        }
    return out
