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
    "account", "account_type", "tax_bucket", "position_category",
    "asset_class", "ticker", "description", "quantity", "price",
    "value", "cost", "unrealized_gl",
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


def _finish(df: pd.DataFrame) -> pd.DataFrame:
    """Add derived fields and guarantee the column set."""
    overrides = _overrides()
    df = df.copy()
    for col in ("ticker", "description", "asset_class"):
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].fillna("").astype(str)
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
        "account_type": raw.get("account_type", ""),
        "ticker": raw.get("ticker", ""),
        "description": raw.get("description", ""),
        "asset_class": raw.get("asset_class", ""),
        "quantity": _num(raw.get("quantity", pd.Series("", index=raw.index))),
        "price": _num(raw.get("price", pd.Series("", index=raw.index))),
        "value": _num(raw["value"]),
        "cost": _num(raw.get("cost_basis", pd.Series("", index=raw.index))),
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
    rows = []
    for account, total in totals.items():
        expected = balances.get(str(account).strip().lower())
        rows.append({
            "account": account,
            "positions_total": float(total),
            "balance": expected,
            "difference": None if expected is None else round(float(total) - expected, 2),
        })
    return rows


def get_positions(snapshot: str, account: str | None = None, bucket: str | None = None,
                  category: str | None = None, account_type: str | None = None,
                  q: str | None = None) -> dict:
    df = load_positions(snapshot)
    source = snapshot_source(snapshot)
    reconciliation = _reconcile(snapshot, df) if source == "positions.csv" else None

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
        "categories": CATEGORIES,
        "account_types": ACCOUNT_TYPES,
    }
