#!/usr/bin/env python3
"""Convert legacy investment snapshots to the granular positions.csv format.

Each snapshot folder gets a ``positions.csv`` (one row per position per
account) built from what the old per-account holdings files contained. Nothing
is invented: a balance-only account stays one row with an unknown asset class,
and a combined export keeps account type Unknown. The original CSVs are not
touched. Totals are checked against the legacy loader before anything is
written.

Usage (from the repo root, pointing at the data directory):

    DATA_MODE=production PRODUCTION_DATA_DIR=~/path/to/data \\
        python3 scripts/convert_snapshots_to_positions.py [--snapshot NAME] [--dry-run] [--force]

Snapshots that already have a positions.csv are skipped unless --force.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.config import PORTFOLIO_ROOT  # noqa: E402
from backend.app.services import holdings_loader, positions_service  # noqa: E402

COLUMNS = ["snapshot_date", "institution", "account", "last4", "account_type", "owner", "ticker",
           "description", "asset_class", "quantity", "price", "value", "cost_basis", "source_file"]


def convert(snapshot: str, dry_run: bool, force: bool) -> str:
    out = PORTFOLIO_ROOT / snapshot / "positions.csv"
    if out.exists() and not force:
        return "skipped (already has positions.csv)"
    legacy = holdings_loader.load_holdings(snapshot)
    if legacy.empty:
        return "skipped (no holdings found)"

    rows = pd.DataFrame({
        "snapshot_date": snapshot,
        "institution": "",
        "account": legacy["account"],
        "last4": "",
        "account_type": legacy["account_type"],
        "owner": "",
        "ticker": legacy["ticker"],
        "description": legacy["description"],
        "asset_class": legacy["asset_class"],
        "quantity": legacy["quantity"],
        "price": legacy["price"],
        "value": legacy["value"],
        "cost_basis": legacy["cost"],
        "source_file": "converted from legacy holdings files",
    })[COLUMNS]

    # Safety check: the new file must reproduce the legacy totals exactly.
    legacy_by_account = legacy.groupby("account")["value"].sum().round(2)
    new_by_account = rows.groupby("account")["value"].sum().round(2)
    if not legacy_by_account.equals(new_by_account):
        raise SystemExit(f"{snapshot}: per-account totals differ after conversion; not writing.")

    if dry_run:
        return f"would write {len(rows)} rows, total ${rows['value'].sum():,.2f}"
    rows.to_csv(out, index=False)
    check = positions_service.load_positions(snapshot)["value"].sum()
    if abs(check - rows["value"].sum()) > 0.01:
        out.unlink()
        raise SystemExit(f"{snapshot}: re-read total ${check:,.2f} does not match; file removed.")
    return f"wrote {len(rows)} rows, total ${check:,.2f}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--snapshot", help="convert only this snapshot folder name")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="overwrite an existing positions.csv")
    args = ap.parse_args()

    snapshots = [args.snapshot] if args.snapshot else sorted(holdings_loader.get_snapshots())
    for snap in snapshots:
        print(f"{snap}: {convert(snap, args.dry_run, args.force)}")


if __name__ == "__main__":
    main()
