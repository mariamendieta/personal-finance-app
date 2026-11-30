"""Account, bucket and household returns between snapshots.

Method: Modified Dietz within each period between two consecutive snapshots,
chained across periods (time-weighted) for longer windows.

    gain   = end value - start value - net flows
    return = gain / (start value + sum(flow * share of period it was invested))

Needs, per period: account values at both snapshot dates, and a ``flows.csv``
in the end snapshot's folder listing money in and out since the previous
snapshot (columns: date, account, type, amount; positive = into the account,
negative = out). Without that file the return is not computed (a change in
value alone would count deposits as market gains); the value change is still
reported.

Groups (household, bucket) are aggregated as sum(gain) / sum(denominator), not
by averaging account returns, so transfers between our own accounts cancel out
at household level and weights stay correct.
"""

from __future__ import annotations

import json
import re
from datetime import date

import pandas as pd

from ..config import DATA_DIR, PORTFOLIO_ROOT
from . import portfolio_service, positions_service

# Flow types that are NOT money moving in or out of the account.
NON_FLOW_TYPES = {"fee", "fees", "dividend", "interest", "reinvest", "reinvestment"}
BASELINE_TOLERANCE_DAYS = 7


# ── Pure maths (unit-tested) ───────────────────────────────────────────────

def dietz(start_value: float, end_value: float, flows: list[tuple[int, float]], days: int):
    """Return (gain, denominator) for one account over one period.

    flows: (day offset from period start, amount); positive = money in.
    A flow on day d was invested for (days - d) / days of the period.
    """
    net = sum(a for _, a in flows)
    gain = end_value - start_value - net
    denom = start_value + sum(a * (days - d) / days for d, a in flows)
    return gain, denom


def chain(returns: list[float]) -> float:
    """Chain period returns into one time-weighted return."""
    total = 1.0
    for r in returns:
        total *= 1 + r
    return total - 1


# ── Data access ────────────────────────────────────────────────────────────

def _to_date(snapshot: str) -> date:
    return date.fromisoformat(snapshot[:10])


def _normalize(name: str) -> str:
    return re.sub(r"\s+", " ", str(name).strip().lower())


def _aliases() -> dict[str, str]:
    """Optional account renames across snapshots: {"old name": "new name"}."""
    path = DATA_DIR / "account_aliases.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return {_normalize(k): _normalize(v) for k, v in data.items()}


def _key(name: str, aliases: dict[str, str]) -> str:
    n = _normalize(name)
    return aliases.get(n, n)


def _account_values(snapshot: str, aliases: dict[str, str]) -> dict[str, dict]:
    df = positions_service.load_positions(snapshot)
    out: dict[str, dict] = {}
    if df.empty:
        return out
    for account, grp in df.groupby("account"):
        out[_key(account, aliases)] = {
            "name": account,
            "account_type": grp["account_type"].iloc[0],
            "bucket": grp["tax_bucket"].iloc[0],
            "value": float(grp["value"].sum()),
        }
    return out


def _load_flows(snapshot: str, start: date, end: date, aliases: dict[str, str]):
    """Flows in (start, end] from the end snapshot's flows.csv.

    Returns None when the file is missing (flows unknown), else a dict
    account key -> list of (day offset from start, amount).
    """
    path = PORTFOLIO_ROOT / snapshot / "flows.csv"
    if not path.exists():
        return None
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    flows: dict[str, list[tuple[int, float]]] = {}
    for _, row in raw.iterrows():
        if str(row.get("type", "")).strip().lower() in NON_FLOW_TYPES:
            continue
        try:
            d = date.fromisoformat(str(row["date"]).strip()[:10])
            amount = float(re.sub(r"[$,\s]", "", str(row["amount"])))
        except (ValueError, KeyError):
            continue
        if not (start < d <= end):
            continue
        flows.setdefault(_key(row.get("account", ""), aliases), []).append(((d - start).days, amount))
    return flows


# ── Window selection ───────────────────────────────────────────────────────

def _pick_window(window: str, end: str, snaps: list[str]) -> tuple[str | None, list[str]]:
    """Return (start snapshot, warnings) for the requested window."""
    warnings: list[str] = []
    earlier = [s for s in snaps if s < end]
    if window == "prev":
        return (earlier[-1] if earlier else None), warnings
    if window == "all":
        return (snaps[0] if snaps[0] < end else None), warnings
    # ytd
    year_end = date(_to_date(end).year - 1, 12, 31)
    baselines = [s for s in earlier
                 if _to_date(s) <= year_end and (year_end - _to_date(s)).days <= BASELINE_TOLERANCE_DAYS]
    if baselines:
        return baselines[-1], warnings
    this_year = [s for s in earlier if s.startswith(str(_to_date(end).year))]
    if this_year:
        warnings.append(
            f"No December 31 baseline snapshot, so YTD is measured from {this_year[0]}, "
            "not January 1. Add a year-end baseline to get a true YTD."
        )
        return this_year[0], warnings
    return None, warnings


# ── Main entry point ───────────────────────────────────────────────────────

def _empty(window: str, end: str, warnings: list[str]) -> dict:
    return {"window": window, "start_snapshot": None, "end_snapshot": end, "periods": [],
            "household": None, "buckets": [], "accounts": [], "series": [], "warnings": warnings}


def get_returns(window: str = "ytd", end: str | None = None) -> dict:
    snaps = sorted(portfolio_service.get_snapshots())
    if not snaps:
        return _empty(window, end or "", ["No snapshots found."])
    end = end or snaps[-1]
    start, warnings = _pick_window(window, end, snaps)
    if start is None:
        return _empty(window, end, warnings + ["Not enough snapshots for this window."])

    aliases = _aliases()
    chain_snaps = [s for s in snaps if start <= s <= end]
    values = {s: _account_values(s, aliases) for s in chain_snaps}

    # Per period, per account entries.
    periods: list[dict] = []
    for prev, cur in zip(chain_snaps, chain_snaps[1:]):
        d0, d1 = _to_date(prev), _to_date(cur)
        days = (d1 - d0).days
        flows = _load_flows(cur, d0, d1, aliases)
        both = [k for k in values[cur] if k in values[prev]]
        only_cur = [values[cur][k]["name"] for k in values[cur] if k not in values[prev]]
        only_prev = [values[prev][k]["name"] for k in values[prev] if k not in values[cur]]
        entries = []
        for k in both:
            v0, v1 = values[prev][k]["value"], values[cur][k]["value"]
            entry = {"key": k, "name": values[cur][k]["name"],
                     "account_type": values[cur][k]["account_type"],
                     "bucket": values[cur][k]["bucket"], "start": v0, "end": v1}
            if flows is None or days <= 0:
                entry.update(net_flows=None, gain=None, denom=None)
            else:
                fl = flows.get(k, [])
                gain, denom = dietz(v0, v1, fl, days)
                entry.update(net_flows=sum(a for _, a in fl), gain=gain, denom=denom)
            entries.append(entry)
        if flows is None:
            warnings.append(f"{cur}: no flows.csv, so returns for {prev} to {cur} cannot be computed (value change only).")
        if only_cur:
            warnings.append(f"{prev} to {cur}: not in the earlier snapshot, left out: {', '.join(sorted(only_cur))}.")
        if only_prev:
            warnings.append(f"{prev} to {cur}: missing from the later snapshot, left out: {', '.join(sorted(only_prev))}.")
        periods.append({"start": prev, "end": cur, "days": days, "flows_known": flows is not None,
                        "entries": entries})

    def aggregate(entries: list[dict]) -> dict:
        """Sum one group's entries for one period."""
        known = [e for e in entries if e["gain"] is not None]
        gain = sum(e["gain"] for e in known)
        denom = sum(e["denom"] for e in known)
        return {
            "start": sum(e["start"] for e in entries), "end": sum(e["end"] for e in entries),
            "net_flows": sum(e["net_flows"] for e in known) if known else None,
            "gain": gain if known else None,
            "ret": (gain / denom) if known and denom > 0 else None,
            "count": len(entries),
        }

    def summarize(select) -> dict | None:
        """Window summary for the entries chosen by `select`."""
        per = [(p, aggregate([e for e in p["entries"] if select(e)])) for p in periods]
        per = [(p, a) for p, a in per if a["count"] > 0]
        if not per:
            return None
        rets = [a["ret"] for _, a in per]
        computable = all(r is not None for r in rets)
        # The bridge (start + flows + gain = end) only holds when the same
        # accounts are counted in every period; otherwise it is not shown.
        account_sets = {frozenset(e["key"] for e in p["entries"] if select(e)) for p, _ in per}
        complete = len(account_sets) == 1 and len(per) == len(periods)
        return {
            "start_value": per[0][1]["start"],
            "end_value": per[-1][1]["end"],
            "value_change": sum(a["end"] - a["start"] for _, a in per),
            "coverage_complete": complete,
            "net_flows": sum(a["net_flows"] for _, a in per) if computable else None,
            "gain": sum(a["gain"] for _, a in per) if computable else None,
            "return_pct": chain(rets) * 100 if computable else None,
            "periods_included": len(per),
            "periods_total": len(periods),
        }

    household = summarize(lambda e: True)
    if household:
        household["accounts_in_latest"] = len(values[end])
        household["accounts_counted"] = len({e["key"] for p in periods for e in p["entries"]})

    buckets = []
    for b in ("Retirement", "Taxable", "Unknown"):
        s = summarize(lambda e, b=b: e["bucket"] == b)
        if s:
            buckets.append({"bucket": b, **s})

    account_keys = {e["key"]: e for p in periods for e in p["entries"]}
    accounts = []
    for k, e in account_keys.items():
        s = summarize(lambda x, k=k: x["key"] == k)
        if s:
            accounts.append({"account": e["name"], "account_type": e["account_type"],
                             "bucket": e["bucket"], "partial": s["periods_included"] < s["periods_total"], **s})
    accounts.sort(key=lambda a: a["end_value"], reverse=True)

    # Cumulative index (100 at start) for the chart; stops at the first period
    # whose return cannot be computed.
    series = [{"date": start, "household": 100.0, "retirement": 100.0, "taxable": 100.0}]
    idx = {"household": 100.0, "retirement": 100.0, "taxable": 100.0}
    selectors = {"household": lambda e: True,
                 "retirement": lambda e: e["bucket"] == "Retirement",
                 "taxable": lambda e: e["bucket"] == "Taxable"}
    alive = dict.fromkeys(idx, True)
    for p in periods:
        point = {"date": p["end"]}
        for name, sel in selectors.items():
            ret = aggregate([e for e in p["entries"] if sel(e)])["ret"]
            if alive[name] and ret is not None:
                idx[name] *= 1 + ret
                point[name] = round(idx[name], 2)
            else:
                alive[name] = False
                point[name] = None
        series.append(point)

    return {
        "window": window, "start_snapshot": start, "end_snapshot": end,
        "periods": [{k: v for k, v in p.items() if k != "entries"} for p in periods],
        "household": household, "buckets": buckets, "accounts": accounts,
        "series": series, "warnings": warnings,
    }
