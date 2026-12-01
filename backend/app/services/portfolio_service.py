"""Dashboard calculations for the Investments page.

Every number here is derived from ``positions_service.load_positions``, the
same granular source the Positions and Returns tabs use, so the views cannot
disagree. The ``asset_class`` keys in the responses hold position categories
(Cash, Fixed Income, US Equity, ...), and accounts of unknown type are kept in
their own "Unknown" bucket rather than being counted as Taxable.
"""

import pandas as pd

from . import account_matching
from .holdings_loader import get_snapshots, invalidate_cache, load_holdings  # noqa: F401 (re-exported)
from .positions_service import load_positions

BUCKETS = ["Retirement", "Taxable", "Unknown"]


def get_summary(snapshot_name: str) -> dict:
    df = load_positions(snapshot_name)
    if df.empty:
        return {"total_value": 0, "snapshot": snapshot_name}
    return {"total_value": float(df["value"].sum()), "snapshot": snapshot_name}


def get_asset_allocation(snapshot_name: str) -> list[dict]:
    df = load_positions(snapshot_name)
    if df.empty:
        return []
    total = df["value"].sum()
    by_cat = df.groupby("position_category")["value"].sum().sort_values(ascending=False)
    return [
        {
            "asset_class": name,
            "value": float(val),
            "percent": round(float(val) / total * 100, 1) if total else 0,
        }
        for name, val in by_cat.items()
    ]


def get_by_account(snapshot_name: str) -> list[dict]:
    df = load_positions(snapshot_name)
    if df.empty:
        return []
    total = df["value"].sum()
    acct = df.groupby(["account", "account_label", "institution", "owner", "account_type"]).agg(
        value=("value", "sum"),
        cost=("cost", "sum"),
        unrealized_gl=("unrealized_gl", "sum"),
    ).reset_index().sort_values("value", ascending=False)
    return [
        {
            "account": row["account"],
            "account_label": row["account_label"],
            "institution": row["institution"],
            "owner": row["owner"],
            "account_type": row["account_type"],
            "value": float(row["value"]),
            "cost": float(row["cost"]),
            "unrealized_gl": float(row["unrealized_gl"]),
            "gl_pct": round(float(row["unrealized_gl"]) / row["cost"] * 100, 1) if row["cost"] > 0 else 0,
            "pct_of_portfolio": round(float(row["value"]) / total * 100, 1) if total else 0,
        }
        for _, row in acct.iterrows()
    ]


def get_retirement_vs_taxable(snapshot_name: str) -> dict:
    df = load_positions(snapshot_name)
    empty = {"rows": [], "retirement_total": 0, "taxable_total": 0, "unknown_total": 0, "total": 0}
    if df.empty:
        return empty

    total = df["value"].sum()
    pivot = df.groupby(["position_category", "tax_bucket"])["value"].sum().unstack(fill_value=0)
    for col in BUCKETS:
        if col not in pivot.columns:
            pivot[col] = 0
    pivot["Total"] = pivot[BUCKETS].sum(axis=1)
    pivot = pivot.sort_values("Total", ascending=False)

    totals = {b: float(pivot[b].sum()) for b in BUCKETS}

    def pct(part: float, whole: float) -> float:
        return round(part / whole * 100, 1) if whole else 0

    rows = []
    for category, row in pivot.iterrows():
        rows.append({
            "asset_class": category,
            "retirement": float(row["Retirement"]),
            "pct_retirement": pct(float(row["Retirement"]), totals["Retirement"]),
            "taxable": float(row["Taxable"]),
            "pct_taxable": pct(float(row["Taxable"]), totals["Taxable"]),
            "unknown": float(row["Unknown"]),
            "pct_unknown": pct(float(row["Unknown"]), totals["Unknown"]),
            "total": float(row["Total"]),
            "pct_portfolio": pct(float(row["Total"]), float(total)),
        })

    return {
        "rows": rows,
        "retirement_total": totals["Retirement"],
        "taxable_total": totals["Taxable"],
        "unknown_total": totals["Unknown"],
        "total": float(total),
    }


def get_comparison(current: str, previous: str) -> dict:
    """Change between two snapshots, like for like.

    Only accounts present in both snapshots are compared (matched with the same
    rule the Returns view uses, including ``account_aliases.json``). Snapshots
    often cover different accounts, and adding up everything in each would
    report a new account as growth. The response says how many accounts were
    compared and lists what was left out. The change is a change in value, so
    it includes deposits and withdrawals; see the Returns tab for performance.
    """
    cur_all = load_positions(current)
    old_all = load_positions(previous)

    if cur_all.empty or old_all.empty:
        return {"error": "One or both snapshots have no data"}

    names = account_matching.aliases()
    cur_all = cur_all.assign(_key=cur_all["account"].map(lambda a: account_matching.key(a, names)))
    old_all = old_all.assign(_key=old_all["account"].map(lambda a: account_matching.key(a, names)))
    common = set(cur_all["_key"]) & set(old_all["_key"])
    cur = cur_all[cur_all["_key"].isin(common)]
    old = old_all[old_all["_key"].isin(common)]

    def account_names(df: pd.DataFrame, keys) -> list[str]:
        return sorted(df.loc[df["_key"].isin(keys), "account_label"].unique())

    cur_total = float(cur["value"].sum())
    old_total = float(old["value"].sum())
    change = cur_total - old_total
    pct_change = round(change / old_total * 100, 1) if old_total else 0

    old_ac = old.groupby("position_category")["value"].sum().rename("previous")
    new_ac = cur.groupby("position_category")["value"].sum().rename("current")
    comp = pd.concat([old_ac, new_ac], axis=1).fillna(0)
    comp["change"] = comp["current"] - comp["previous"]
    comp["change_pct"] = ((comp["change"] / comp["previous"]) * 100).round(1)
    comp = comp.sort_values("current", ascending=False)

    by_asset_class = [
        {
            "asset_class": ac,
            "previous": float(row["previous"]),
            "current": float(row["current"]),
            "change": float(row["change"]),
            "change_pct": float(row["change_pct"]) if pd.notna(row["change_pct"]) and row["change_pct"] not in (float("inf"), float("-inf")) else 0,
        }
        for ac, row in comp.iterrows()
    ]

    cur_keys, old_keys = set(cur_all["_key"]), set(old_all["_key"])
    return {
        "current_snapshot": current,
        "previous_snapshot": previous,
        # Like-for-like totals (accounts in both snapshots only).
        "current_total": cur_total,
        "previous_total": old_total,
        "change": change,
        "pct_change": pct_change,
        "by_asset_class": by_asset_class,
        "coverage": {
            "accounts_compared": len(common),
            "accounts_current": len(cur_keys),
            "accounts_previous": len(old_keys),
            "complete": cur_keys == old_keys,
            "all_current_total": float(cur_all["value"].sum()),
            "all_previous_total": float(old_all["value"].sum()),
            "only_in_current": account_names(cur_all, cur_keys - old_keys),
            "only_in_previous": account_names(old_all, old_keys - cur_keys),
        },
    }
