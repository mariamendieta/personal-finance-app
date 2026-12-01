"""Position-level view of a snapshot.

Source of truth, in order:
1. ``<snapshot>/positions.csv`` (one row per position per account, the
   format described in the monthly snapshot runbook), if present.
2. Otherwise the existing holdings loader (``portfolio.py``), so older
   snapshots keep working.

Every position gets two derived fields on top of the raw ones:

- ``tax_bucket``: Retirement / Taxable / Unknown, from ``account_type``.
- ``position_category``: Cash, Fixed Income, US Equity, International
  Equity, Real Estate, Crypto, Alternatives, Other, or Unclassified.

Household-specific ticker overrides go in ``position_category_overrides.json``
in the data directory (``{"TICKER": "Category"}``), not in this file.
"""

from __future__ import annotations

import json
import re
from datetime import date

import pandas as pd

from ..config import DATA_DIR, PORTFOLIO_ROOT
from . import holdings_loader

ACCOUNT_TYPES = ["Taxable", "Roth IRA", "Traditional IRA", "401k"]
RETIREMENT_TYPES = {"Roth IRA", "Traditional IRA", "401k"}

CATEGORIES = [
    "Cash", "Fixed Income", "US Equity", "International Equity",
    "Real Estate", "Crypto", "Alternatives", "Other", "Unclassified",
]

# Public, generic tickers (money market funds, bank sweeps, crypto products).
CASH_TICKERS = {
    "CASH", "SPAXX", "FDRXX", "FZFXX", "VMFXX", "SWVXX", "SNVXX", "MJLXX",
    "QAJDS", "QCERQ", "USD",
}
CRYPTO_TICKERS = {
    "BTC", "ETH", "USDC", "IBIT", "FBTC", "GBTC", "BITO", "ETHA", "ETHE",
    "FETH", "ARKB", "BITB",
}

ASSET_CLASS_TO_CATEGORY = {
    "cash": "Cash",
    "fixed income": "Fixed Income",
    "international fixed income": "Fixed Income",
    "commodities (gold)": "Alternatives",
    "us equity": "US Equity",
    "international equity": "International Equity",
    "real estate": "Real Estate",
    "crypto": "Crypto",
    "alternatives": "Alternatives",
    "unknown": "Unclassified",
    "": "Unclassified",
}

POSITION_COLUMNS = [
    "account", "institution", "owner", "last4", "account_label", "account_type", "tax_bucket", "position_category",
    "asset_class", "ticker", "description", "quantity", "price",
    "value", "cost", "unrealized_gl", "source_file",
]


def _num(series: pd.Series) -> pd.Series:
    cleaned = series.astype(str).str.replace(r"[$,\s]", "", regex=True)
    return pd.to_numeric(cleaned, errors="coerce")  # "" and "nan" become NaN


def normalize_account_type(raw) -> str:
    """Map free-text account types onto the four we track (or Unknown)."""
    t = re.sub(r"[^a-z0-9 ]", "", str(raw or "").lower()).strip()
    if t in ("taxable", "brokerage", "individual", "joint"):
        return "Taxable"
    if t == "roth ira" or t == "roth":
        return "Roth IRA"
    if t in ("traditional ira", "trad ira", "rollover ira", "ira"):
        return "Traditional IRA"
    if t in ("401k", "401 k"):
        return "401k"
    return "Unknown"


def tax_bucket(account_type: str) -> str:
    if account_type in RETIREMENT_TYPES:
        return "Retirement"
    if account_type == "Taxable":
        return "Taxable"
    return "Unknown"


def _overrides() -> dict[str, str]:
    path = DATA_DIR / "position_category_overrides.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return {str(k).upper(): v for k, v in data.items() if v in CATEGORIES}


def position_category(ticker, description, asset_class, overrides: dict[str, str]) -> str:
    t = str(ticker or "").strip().upper()
    desc = str(description or "").upper()
    if t in overrides:
        return overrides[t]
    if t in CASH_TICKERS or "MONEY MARKET" in desc or "DEPOSIT SWEEP" in desc:
        return "Cash"
    if t in CRYPTO_TICKERS or "ETHEREUM" in desc or "BITCOIN" in desc:
        return "Crypto"
    return ASSET_CLASS_TO_CATEGORY.get(str(asset_class or "").strip().lower(), "Other")


def account_label(institution, account, owner) -> str:
    """Readable account name: bank, account and whose it is, without repeating the owner."""
    inst, acct, own = (str(x or "").strip() for x in (institution, account, owner))
    label = f"{inst} · {acct}" if inst and inst.lower() not in acct.lower() else acct
    if own and own.lower() not in acct.lower():
        label += f" ({own})"
    return label


def _finish(df: pd.DataFrame) -> pd.DataFrame:
    """Add derived fields and guarantee the column set."""
    overrides = _overrides()
    df = df.copy()
    for col in ("ticker", "description", "asset_class", "source_file", "institution", "owner", "last4"):
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].fillna("").astype(str)
    df["account_label"] = [account_label(i, a, o) for i, a, o in zip(df["institution"], df["account"], df["owner"])]
    df["account_type"] = df["account_type"].map(normalize_account_type)
    df["tax_bucket"] = df["account_type"].map(tax_bucket)
    df["position_category"] = [
        position_category(t, d, a, overrides)
        for t, d, a in zip(df["ticker"], df["description"], df["asset_class"])
    ]
    for col in ("quantity", "price", "value", "cost", "unrealized_gl"):
        if col not in df.columns:
            df[col] = None
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df[POSITION_COLUMNS]


def _read_positions_csv(path) -> pd.DataFrame:
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    df = pd.DataFrame({
        "account": raw["account"].str.strip(),
        "institution": raw.get("institution", ""),
        "owner": raw.get("owner", ""),
        "last4": raw.get("last4", ""),
        "account_type": raw.get("account_type", ""),
        "ticker": raw.get("ticker", ""),
        "description": raw.get("description", ""),
        "asset_class": raw.get("asset_class", ""),
        "quantity": _num(raw.get("quantity", pd.Series("", index=raw.index))),
        "price": _num(raw.get("price", pd.Series("", index=raw.index))),
        "value": _num(raw["value"]),
        "cost": _num(raw.get("cost_basis", pd.Series("", index=raw.index))),
        "source_file": raw.get("source_file", ""),
    })
    df["unrealized_gl"] = df["value"] - df["cost"]
    return df


def snapshot_source(snapshot: str) -> str:
    return "positions.csv" if (PORTFOLIO_ROOT / snapshot / "positions.csv").exists() else "holdings"


def load_positions(snapshot: str) -> pd.DataFrame:
    path = PORTFOLIO_ROOT / snapshot / "positions.csv"
    if path.exists():
        return _finish(_read_positions_csv(path))
    holdings = holdings_loader.load_holdings(snapshot)
    if holdings.empty:
        return _finish(pd.DataFrame(columns=["account", "account_type", "value"]))
    return _finish(holdings)


def _allowances() -> dict[tuple[str, str], dict]:
    """Per-account allowances from ``collection_manifest.json`` in the data directory.

    The household can record, per investment account, how many days its data may
    lag the snapshot (``max_data_lag_days``, e.g. a 401(k) whose plan posts values
    a few days late), a dollar tolerance for positions vs balance
    (``reconcile_tolerance``, for live-priced accounts), and whether the account
    was skipped on purpose (``status: "deferred"``). Keyed by (institution, last4).
    Without the file there are no allowances and every difference is flagged.
    """
    path = DATA_DIR / "collection_manifest.json"
    if not path.exists():
        return {}
    try:
        manifest = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return {(str(a.get("institution", "")), str(a.get("last4", ""))): a
            for a in manifest.get("investments", [])}


def _records(df: pd.DataFrame) -> list[dict]:
    out = df.astype(object).where(df.notna(), None)
    return out.to_dict(orient="records")


def _reconcile(snapshot: str, df: pd.DataFrame) -> list[dict] | None:
    """Compare per-account position totals with account-balances.csv.

    Only meaningful for positions.csv snapshots (the runbook requires the two
    to agree to the cent). Returns None when there is nothing to compare.
    """
    snap_dir = PORTFOLIO_ROOT / snapshot
    candidates = [snap_dir / "Investments&Balances" / "account-balances.csv",
                  snap_dir / "account-balances.csv"]
    path = next((p for p in candidates if p.exists()), None)
    if path is None:
        return None
    bal = pd.read_csv(path)
    if "Account" not in bal.columns or "Balance" not in bal.columns:
        return None
    bal = bal[bal["Account"].astype(str).str.upper() != "TOTAL"]
    balances = {str(a).strip().lower(): float(b) for a, b in zip(bal["Account"], bal["Balance"])}
    totals = df.groupby("account")["value"].sum()
    allow = _allowances()
    ids = df.groupby("account")[["institution", "last4"]].first()
    rows = []
    for account, total in totals.items():
        expected = balances.get(str(account).strip().lower())
        tol = allow.get((ids.loc[account, "institution"], ids.loc[account, "last4"]), {}).get("reconcile_tolerance")
        rows.append({
            "account": account,
            "tolerance": tol,
            "positions_total": float(total),
            "balance": expected,
            "difference": None if expected is None else round(float(total) - expected, 2),
        })
    return rows


_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def get_freshness(df: pd.DataFrame, snapshot: str) -> list[dict]:
    """Accounts whose data is older than the snapshot date.

    A row's source_file can carry a date ("valued 2026-11-27", "carried forward
    from 2026-11-08"). Accounts with a date earlier than the snapshot's are
    reported, oldest first, so stale data is visible instead of looking current.
    """
    try:
        snap_date = date.fromisoformat(snapshot[:10])
    except ValueError:
        return []
    out = []
    allow = _allowances()
    for account, grp in df.groupby("account"):
        entry = allow.get((grp["institution"].iloc[0], grp["last4"].iloc[0]), {})
        dates = []
        for src in grp["source_file"].dropna().astype(str).unique():
            for found in _DATE_RE.findall(src):
                try:
                    dates.append(date.fromisoformat(found))
                except ValueError:
                    pass
        if not dates:
            continue
        oldest = min(dates)
        days_old = (snap_date - oldest).days
        if days_old > int(entry.get("max_data_lag_days", 0)):
            out.append({"account": account, "as_of": oldest.isoformat(),
                        "days_old": days_old, "value": float(grp["value"].sum()),
                        "deferred": entry.get("status") == "deferred",
                        "note": entry.get("note", "") if entry.get("status") == "deferred" else ""})
    return sorted(out, key=lambda x: -x["days_old"])


def get_concentration(snapshot: str, top: int = 10) -> dict:
    """Largest single holdings, consolidated across accounts by ticker.

    Cash and positions without a ticker (balance-only accounts) are left out.
    Percentages are of the whole portfolio, cash included.
    """
    df = load_positions(snapshot)
    total = float(df["value"].sum()) if not df.empty else 0.0
    held = df[(df["ticker"].str.strip() != "") & (df["position_category"] != "Cash")]
    rows = []
    for ticker, grp in held.groupby("ticker"):
        value = float(grp["value"].sum())
        desc = grp.sort_values("value", ascending=False)["description"].iloc[0]
        rows.append({"ticker": ticker, "description": desc, "value": value,
                     "pct_of_total": round(value / total * 100, 2) if total else 0,
                     "accounts": int(grp["account"].nunique()),
                     "category": grp["position_category"].iloc[0]})
    rows.sort(key=lambda r: -r["value"])
    items = rows[:top]
    return {"snapshot": snapshot, "total_value": total, "items": items,
            "top_pct": round(sum(r["pct_of_total"] for r in items), 2)}


def get_cash_location(snapshot: str) -> dict:
    """Where the cash sits: share of each bucket and each account held in cash.

    The Allocation vs Target view works on the whole portfolio, so cash parked
    inside retirement accounts can hide behind a healthy overall mix. This view
    shows cash as a percentage of its own bucket and of its own account.
    Every investment account is listed, including those holding no cash.
    """
    df = load_positions(snapshot)
    total = float(df["value"].sum()) if not df.empty else 0.0
    if df.empty:
        return {"snapshot": snapshot, "total_value": 0.0, "cash_total": 0.0, "buckets": [], "accounts": []}
    is_cash = df["position_category"] == "Cash"

    def pct(part: float, whole: float) -> float:
        return round(part / whole * 100, 2) if whole else 0.0

    buckets = []
    for bucket, grp in df.groupby("tax_bucket"):
        cash = float(grp.loc[grp["position_category"] == "Cash", "value"].sum())
        buckets.append({"bucket": bucket, "cash": cash, "total": float(grp["value"].sum()),
                        "pct": pct(cash, float(grp["value"].sum()))})
    buckets.sort(key=lambda b: -b["cash"])

    accounts = []
    for (account, account_type, bucket), grp in df.groupby(["account", "account_type", "tax_bucket"]):
        cash = float(grp.loc[grp["position_category"] == "Cash", "value"].sum())
        accounts.append({"account": account, "account_label": grp["account_label"].iloc[0],
                         "institution": grp["institution"].iloc[0], "owner": grp["owner"].iloc[0],
                         "last4": grp["last4"].iloc[0],
                         "account_type": account_type, "bucket": bucket,
                         "cash": cash, "total": float(grp["value"].sum()),
                         "pct": pct(cash, float(grp["value"].sum()))})
    accounts.sort(key=lambda a: (-a["cash"], -a["total"]))
    cash_total = float(df.loc[is_cash, "value"].sum())
    return {"snapshot": snapshot, "total_value": total, "cash_total": cash_total,
            "cash_pct": pct(cash_total, total), "buckets": buckets, "accounts": accounts}


def get_positions(snapshot: str, account: str | None = None, bucket: str | None = None,
                  category: str | None = None, account_type: str | None = None,
                  q: str | None = None) -> dict:
    df = load_positions(snapshot)
    source = snapshot_source(snapshot)
    reconciliation = _reconcile(snapshot, df) if source == "positions.csv" else None
    freshness = get_freshness(df, snapshot)

    # Data-quality numbers describe the whole snapshot, not the filtered view.
    total_value = float(df["value"].sum())
    quality = {
        "unknown_account_type_value": float(df.loc[df["account_type"] == "Unknown", "value"].sum()),
        "unclassified_value": float(df.loc[df["position_category"] == "Unclassified", "value"].sum()),
        "missing_cost_count": int(df["cost"].isna().sum()),
        "total_value": total_value,
    }

    if account:
        df = df[df["account"] == account]
    if bucket:
        df = df[df["tax_bucket"] == bucket]
    if account_type:
        df = df[df["account_type"] == account_type]
    if category:
        df = df[df["position_category"] == category]
    if q:
        needle = q.strip().lower()
        df = df[df["ticker"].str.lower().str.contains(needle, regex=False)
                | df["description"].str.lower().str.contains(needle, regex=False)]

    df = df.sort_values("value", ascending=False)
    return {
        "snapshot": snapshot,
        "source": source,
        "rows": _records(df),
        "totals": {
            "value": float(df["value"].sum()),
            "cost": float(df["cost"].sum()),
            "unrealized_gl": float(df["unrealized_gl"].sum()),
            "count": int(len(df)),
        },
        "quality": quality,
        "reconciliation": reconciliation,
        "freshness": freshness,
        "categories": CATEGORIES,
        "account_types": ACCOUNT_TYPES,
    }
