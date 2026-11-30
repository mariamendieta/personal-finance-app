"""Snapshot discovery and the legacy holdings loader.

The legacy loader runs ``portfolio.py`` from the data directory against a
snapshot's per-account CSV files. It is only the fallback for snapshots that
have no ``positions.csv``; everything else should go through
``positions_service.load_positions``, the single source for all views.
"""

import importlib.util
import types
from functools import lru_cache

import pandas as pd

from ..config import DATA_DIR, PORTFOLIO_ROOT


def _load_portfolio_module():
    """Import the portfolio.py module from the data directory."""
    module_path = DATA_DIR / "portfolio.py"
    spec = importlib.util.spec_from_file_location("portfolio", str(module_path))
    mod = types.ModuleType("portfolio")
    mod.__file__ = str(module_path)
    spec.loader.exec_module(mod)
    return mod


def get_snapshots() -> list[str]:
    if not PORTFOLIO_ROOT.exists():
        return []
    return sorted(
        [d.name for d in PORTFOLIO_ROOT.iterdir()
         if d.is_dir() and d.name[:4].isdigit()],
        reverse=True,
    )


@lru_cache(maxsize=16)  # returns view loads every snapshot, so keep them all cached
def load_holdings(snapshot_name: str) -> pd.DataFrame:
    mod = _load_portfolio_module()
    snapshot_dir = PORTFOLIO_ROOT / snapshot_name
    inv_dir = snapshot_dir / "Investments&Balances"
    mod.DATA_DIR = inv_dir if inv_dir.exists() else snapshot_dir
    return mod.load_all_holdings()


def invalidate_cache():
    load_holdings.cache_clear()
