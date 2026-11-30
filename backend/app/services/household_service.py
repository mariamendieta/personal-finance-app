"""Household financial picture: what we own and owe, and how cash is flowing.

Brings together the latest investment snapshot, bank balances (``balances.json``),
liabilities (``liabilities.json``), an optional home value (``household.json``)
and the cash-flow data. It never guesses: anything missing is listed under
``gaps`` and left out of the totals that depend on it. For example, net worth
including the home is only reported when a home value is provided.
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import pandas as pd

from ..config import DATA_DIR
from . import balances_service, cashflow_service, holdings_loader, positions_service

STALE_BANK_DAYS = 14
WINDOWS = (3, 6, 12)


# ── Small pure helpers (unit-tested) ───────────────────────────────────────

def last_complete_month(latest_date: date, months: list[str]) -> str | None:
    """Latest month in `months` ("YYYY-MM-01") treated as fully covered.

    The month holding the latest transaction is incomplete unless the data
    reaches within 5 days of its end.
    """
    if not months:
        return None
    ordered = sorted(months)
    last = date.fromisoformat(ordered[-1][:10])
    nxt = date(last.year + (last.month == 12), last.month % 12 + 1, 1)
    month_end = nxt - timedelta(days=1)
    if latest_date >= month_end - timedelta(days=5):
        return ordered[-1]
    return ordered[-2] if len(ordered) > 1 else None


def window_metrics(rows: list[dict]) -> dict:
    """Income, spending, net and savings rate over a list of monthly rows."""
    income = sum(r["income"] for r in rows)
    spending = sum(r["spending"] for r in rows)
    net = income - spending
    n = len(rows)
    return {
        "months": n,
        "income": income,
        "spending": spending,
        "net": net,
        "savings_rate": round(net / income * 100, 1) if income > 0 else None,
        "avg_monthly_spending": spending / n if n else 0.0,
    }


# ── Data access ────────────────────────────────────────────────────────────

def _read_json(name: str) -> dict:
    path = DATA_DIR / name
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def _latest_bank_balances() -> list[dict]:
    """Most recent known balance per bank account, with its date."""
    latest: dict[str, tuple[str, float]] = {}
    for day, accounts in sorted(balances_service.get_all_balances().items()):
        for account, balance in accounts.items():
            latest[account] = (day, float(balance))
    return [{"account": a, "balance": b, "as_of": d} for a, (d, b) in sorted(latest.items())]


def _cashflow_metrics() -> dict:
    empty = {"last_complete_month": None, "latest_data_date": None, "windows": {}}
    try:
        df = cashflow_service.get_cashflow_data(60)
        monthly = cashflow_service.get_net_income(60)
    except Exception:  # missing or unreadable cash-flow data
        return empty
    if df is None or df.empty or not monthly:
        return empty
    latest = pd.to_datetime(df["post_date"]).max().date()
    months = [m["month"][:10] for m in monthly]
    complete = last_complete_month(latest, months)
    usable = [m for m in monthly if complete and m["month"][:10] <= complete]
    return {
        "last_complete_month": complete,
        "latest_data_date": latest.isoformat(),
        "windows": {str(n): window_metrics(usable[-n:]) for n in WINDOWS if len(usable) >= 1},
    }


# ── Main entry point ───────────────────────────────────────────────────────

def get_household() -> dict:
    gaps: list[str] = []
    snaps = holdings_loader.get_snapshots()
    pos = positions_service.load_positions(snaps[0]) if snaps else pd.DataFrame(columns=positions_service.POSITION_COLUMNS)
    snapshot = snaps[0] if snaps else None

    def bucket_total(name: str) -> float:
        return float(pos.loc[pos["tax_bucket"] == name, "value"].sum()) if not pos.empty else 0.0

    invest_total = float(pos["value"].sum()) if not pos.empty else 0.0
    taxable_cash = float(pos.loc[(pos["tax_bucket"] == "Taxable") & (pos["position_category"] == "Cash"), "value"].sum()) if not pos.empty else 0.0
    investments = {
        "snapshot": snapshot, "total": invest_total,
        "retirement": bucket_total("Retirement"), "taxable": bucket_total("Taxable"),
        "unknown": bucket_total("Unknown"), "cash_in_taxable_accounts": taxable_cash,
    }
    if investments["unknown"] > 0:
        gaps.append("Some investment accounts have an unknown type.")

    # Bank cash, with staleness measured against the investment snapshot date.
    bank = _latest_bank_balances()
    snap_day = date.fromisoformat(snapshot[:10]) if snapshot else date.today()
    for b in bank:
        b["days_old"] = (snap_day - date.fromisoformat(b["as_of"])).days
    bank_total = sum(b["balance"] for b in bank)
    stale = [b for b in bank if b["days_old"] > STALE_BANK_DAYS]
    if not bank:
        gaps.append("No bank balances on file (balances.json).")
    elif stale:
        gaps.append("Bank balances older than %d days: %s." % (STALE_BANK_DAYS, ", ".join(f"{b['account']} ({b['as_of']})" for b in stale)))

    # Liabilities and home.
    liab = _read_json("liabilities.json")
    items = liab.get("items", [])
    debt_total = sum(float(i.get("principal_balance") or 0) for i in items)
    if not items:
        gaps.append("No liabilities on file (liabilities.json).")
    home_raw = _read_json("household.json").get("home_value")
    home = None
    if isinstance(home_raw, dict) and home_raw.get("value"):
        home = {"value": float(home_raw["value"]), "as_of": home_raw.get("as_of"), "source": home_raw.get("source", "")}
    else:
        gaps.append("No home value provided (household.json), so net worth including the home is not shown.")

    financial_assets = invest_total + bank_total
    net_worth = {
        "financial_assets": financial_assets,
        "debt": debt_total,
        "financial_net_of_debt": financial_assets - debt_total,
        "including_home": (financial_assets + home["value"] - debt_total) if home else None,
    }

    cash = _cashflow_metrics()
    if cash["latest_data_date"]:
        gaps.append(f"Cash-flow data runs to {cash['latest_data_date']}; metrics use complete months through {cash['last_complete_month'][:7]}.")
    else:
        gaps.append("No cash-flow data found.")

    # Liquidity: bank cash plus cash and money market in taxable investment accounts.
    liquid = bank_total + taxable_cash
    six = cash["windows"].get("6")
    avg_spend = six["avg_monthly_spending"] if six else 0.0
    liquidity = {
        "bank_cash": bank_total, "taxable_cash": taxable_cash, "liquid_total": liquid,
        "avg_monthly_spending_6m": avg_spend,
        "runway_months": round(liquid / avg_spend, 1) if avg_spend > 0 else None,
        "runway_months_bank_only": round(bank_total / avg_spend, 1) if avg_spend > 0 else None,
    }

    return {
        "snapshot": snapshot,
        "assets": {"investments": investments, "bank_cash": {"total": bank_total, "accounts": bank}, "home": home},
        "liabilities": {"total": debt_total, "items": items},
        "net_worth": net_worth,
        "cashflow": cash,
        "liquidity": liquidity,
        "gaps": gaps,
    }
