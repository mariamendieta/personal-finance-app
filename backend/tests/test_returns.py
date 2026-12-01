"""Tests for positions and returns. Run from the repo root:

    python3 -m unittest backend.tests.test_returns -v

Uses a throwaway data directory with made-up snapshots, never real data.
"""

import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

_TMP = tempfile.TemporaryDirectory()
os.environ["DATA_MODE"] = "production"
os.environ["PRODUCTION_DATA_DIR"] = _TMP.name

from backend.app.services import household_service, portfolio_service, positions_service, returns_service, target_service  # noqa: E402

ROOT = Path(_TMP.name) / "InvestmentPortfolio"

HEADER = "snapshot_date,institution,account,last4,account_type,owner,ticker,description,asset_class,quantity,price,value,cost_basis,source_file\n"


def write_snapshot(name, rows, flows=None):
    d = ROOT / name
    d.mkdir(parents=True, exist_ok=True)
    lines = [HEADER]
    for account, atype, ticker, desc, aclass, value, cost in rows:
        lines.append(f"{name},X,{account},,{atype},,{ticker},{desc},{aclass},,,{value},{cost},f.csv\n")
    (d / "positions.csv").write_text("".join(lines))
    if flows is not None:
        (d / "flows.csv").write_text("date,institution,account,last4,type,amount,description,source_file\n" + flows)


class DietzMath(unittest.TestCase):
    def test_mid_period_deposit(self):
        # 31-day period, 100 deposited on day 15: invested for 16/31 of the period.
        gain, denom = returns_service.dietz(1000, 1130, [(15, 100)], 31)
        self.assertAlmostEqual(gain, 30)
        self.assertAlmostEqual(denom, 1000 + 100 * 16 / 31)

    def test_no_flows_is_simple_return(self):
        gain, denom = returns_service.dietz(200, 210, [], 30)
        self.assertAlmostEqual(gain / denom, 0.05)

    def test_chain(self):
        self.assertAlmostEqual(returns_service.chain([0.10, -0.10]), -0.01)


class Categories(unittest.TestCase):
    def test_cash_crypto_and_overrides(self):
        pc = positions_service.position_category
        self.assertEqual(pc("MJLXX", "JPMORGAN LIQUID ASSETS MONEY MARKET", "Equity", {}), "Cash")
        self.assertEqual(pc("QCERQ", "x", "", {}), "Cash")
        self.assertEqual(pc("ETHE", "GRAYSCALE ETHEREUM STAKING ETF", "Alternatives", {}), "Crypto")
        self.assertEqual(pc("VOO", "S&P 500", "US Equity", {}), "US Equity")
        self.assertEqual(pc("ZZZ", "x", "Unknown", {}), "Unclassified")
        self.assertEqual(pc("ZZZ", "x", "US Equity", {"ZZZ": "Alternatives"}), "Alternatives")

    def test_account_type_and_bucket(self):
        self.assertEqual(positions_service.normalize_account_type("Roth IRA"), "Roth IRA")
        self.assertEqual(positions_service.normalize_account_type("401(k)"), "401k")
        self.assertEqual(positions_service.normalize_account_type("Something"), "Unknown")
        self.assertEqual(positions_service.tax_bucket("Traditional IRA"), "Retirement")
        self.assertEqual(positions_service.tax_bucket("Taxable"), "Taxable")
        self.assertEqual(positions_service.tax_bucket("Unknown"), "Unknown")


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Brokerage: 1000 -> 1130 with a 100 deposit on Jan 15 (gain 30).
        # IRA: 500 -> 520 with no flows (gain 20).
        write_snapshot("2025-12-31", [
            ("Brokerage", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 800, 700),
            ("Brokerage", "Taxable", "MJLXX", "MONEY MARKET", "Cash", 200, 200),
            ("IRA", "Roth IRA", "VTI", "Total Market", "US Equity", 500, 400),
        ])
        write_snapshot("2026-01-31", [
            ("Brokerage", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 930, 800),
            ("Brokerage", "Taxable", "MJLXX", "MONEY MARKET", "Cash", 200, 200),
            ("IRA", "Roth IRA", "VTI", "Total Market", "US Equity", 520, 400),
        ], flows="2026-01-15,X,Brokerage,,deposit,100,paycheck,f\n2026-01-20,X,Brokerage,,fee,-5,fee,f\n")
        # Third snapshot has no flows.csv.
        write_snapshot("2026-02-28", [
            ("Brokerage", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 950, 800),
            ("Brokerage", "Taxable", "MJLXX", "MONEY MARKET", "Cash", 200, 200),
            ("IRA", "Roth IRA", "VTI", "Total Market", "US Equity", 530, 400),
        ])

    def test_positions_fields_and_filters(self):
        r = positions_service.get_positions("2026-01-31")
        self.assertEqual(r["source"], "positions.csv")
        self.assertEqual(r["totals"]["count"], 3)
        cash = positions_service.get_positions("2026-01-31", category="Cash")
        self.assertEqual(cash["totals"]["value"], 200)
        ret = positions_service.get_positions("2026-01-31", bucket="Retirement")
        self.assertEqual([x["account"] for x in ret["rows"]], ["IRA"])
        self.assertEqual(r["rows"][0]["unrealized_gl"], 130)

    def test_ytd_returns_with_flows(self):
        r = returns_service.get_returns("ytd", end="2026-01-31")
        self.assertEqual(r["start_snapshot"], "2025-12-31")
        brok = next(a for a in r["accounts"] if a["account"] == "Brokerage")
        # gain = 1130 - 1000 - 100 = 30 ; denom = 1000 + 100 * 16/31 ; fee row ignored
        self.assertAlmostEqual(brok["gain"], 30)
        self.assertAlmostEqual(brok["return_pct"], 30 / (1000 + 100 * 16 / 31) * 100, places=6)
        h = r["household"]
        self.assertAlmostEqual(h["gain"], 50)  # 30 + 20
        self.assertAlmostEqual(h["net_flows"], 100)
        self.assertAlmostEqual(h["start_value"] + h["net_flows"] + h["gain"], h["end_value"])
        self.assertTrue(h["coverage_complete"])
        self.assertEqual([b["bucket"] for b in r["buckets"]], ["Retirement", "Taxable"])

    def test_missing_flows_file_gives_no_return(self):
        r = returns_service.get_returns("ytd", end="2026-02-28")
        self.assertIsNone(r["household"]["return_pct"])
        self.assertEqual(r["household"]["value_change"], 1680 - 1500)
        self.assertTrue(any("no flows.csv" in w for w in r["warnings"]))

    def test_account_missing_at_the_end_is_excluded_and_flagged(self):
        d = ROOT / "2026-03-31"
        write_snapshot("2026-03-31", [("Brokerage", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 1000, 800)],
                       flows="")
        try:
            r = returns_service.get_returns("all", end="2026-03-31")
            h = r["household"]
            self.assertTrue(h["coverage_complete"])            # only the accounts at both ends are counted
            self.assertEqual([a["account"] for a in r["accounts"]], ["Brokerage"])
            self.assertTrue(any("Not counted" in w and "IRA" in w for w in r["warnings"]))
        finally:
            for f in d.iterdir():
                f.unlink()
            d.rmdir()

    def test_partial_snapshot_is_skipped_but_its_flows_count(self):
        # Baseline and end have both accounts; the middle snapshot lacks the IRA, so it is not used.
        names = ["2026-12-31", "2027-02-15", "2027-04-30"]
        write_snapshot("2026-12-31", [("Brokerage", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 1000, 900),
                                      ("IRA", "Roth IRA", "VTI", "Total Market", "US Equity", 500, 400)])
        write_snapshot("2027-02-15", [("Brokerage", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 1080, 900)],
                       flows="2027-02-10,X,Brokerage,,deposit,100,paycheck,f\n")
        write_snapshot("2027-04-30", [("Brokerage", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 1200, 900),
                                      ("IRA", "Roth IRA", "VTI", "Total Market", "US Equity", 480, 400)],
                       flows="2027-03-20,X,IRA,,withdrawal,-50,f,f\n")
        try:
            r = returns_service.get_returns("ytd", end="2027-04-30")
            self.assertEqual(r["start_snapshot"], "2026-12-31")
            self.assertEqual(len(r["periods"]), 1)                                  # one period, baseline to end
            self.assertTrue(any("Partial snapshots not used" in w and "2027-02-15" in w for w in r["warnings"]))
            h = r["household"]
            # Brokerage: gain 100, denominator 1000 + 100*(120-41)/120 ; IRA: gain 30, denominator 500 - 50*(120-79)/120
            denom = (1000 + 100 * 79 / 120) + (500 - 50 * 41 / 120)
            self.assertAlmostEqual(h["gain"], 130)
            self.assertAlmostEqual(h["net_flows"], 50)
            self.assertAlmostEqual(h["return_pct"], 130 / denom * 100, places=6)
            self.assertTrue(h["coverage_complete"])
        finally:
            for n in names:
                d = ROOT / n
                for f in d.iterdir():
                    f.unlink()
                d.rmdir()

    def test_bucket_comes_from_the_latest_snapshot(self):
        # The baseline labels the account with an unknown type; the end snapshot says Taxable.
        names = ["2027-12-31", "2028-04-30"]
        write_snapshot("2027-12-31", [("Brokerage", "", "VOO", "S&P 500 ETF", "US Equity", 1000, 900)])
        write_snapshot("2028-04-30", [("Brokerage", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 1100, 900)], flows="")
        try:
            r = returns_service.get_returns("ytd", end="2028-04-30")
            self.assertEqual([b["bucket"] for b in r["buckets"]], ["Taxable"])      # no stray Unknown bucket
            self.assertEqual(r["accounts"][0]["account_type"], "Taxable")
        finally:
            for n in names:
                d = ROOT / n
                for f in d.iterdir():
                    f.unlink()
                d.rmdir()

    def test_prev_window(self):
        r = returns_service.get_returns("prev", end="2026-01-31")
        self.assertEqual(r["start_snapshot"], "2025-12-31")

    def test_ytd_without_baseline_warns(self):
        r = returns_service.get_returns("ytd", end="2026-02-28")
        self.assertEqual(r["start_snapshot"], "2025-12-31")  # baseline exists here
        os.rename(ROOT / "2025-12-31", ROOT / "2025-12-01-hidden")
        try:
            r2 = returns_service.get_returns("ytd", end="2026-02-28")
            self.assertEqual(r2["start_snapshot"], "2026-01-31")
            self.assertTrue(any("December 31 baseline" in w for w in r2["warnings"]))
        finally:
            os.rename(ROOT / "2025-12-01-hidden", ROOT / "2025-12-31")


class DashboardsShareOneSource(unittest.TestCase):
    """Every Dashboard calculation must agree with the Positions view."""

    SNAP = "2026-02-28"

    @classmethod
    def setUpClass(cls):
        write_snapshot("2026-02-28", [
            ("Brokerage", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 950, 800),
            ("Brokerage", "Taxable", "MJLXX", "MONEY MARKET", "Cash", 200, ""),
            ("IRA", "Roth IRA", "VTI", "Total Market", "US Equity", 530, 400),
            ("Combined export", "", "XYZ", "Unknown thing", "Unknown", 1000, ""),
        ])
        write_snapshot("2026-01-31", [
            ("Brokerage", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 900, 800),
            ("Brokerage", "Taxable", "MJLXX", "MONEY MARKET", "Cash", 150, ""),
        ])

    def test_totals_agree_across_views(self):
        positions_total = positions_service.get_positions(self.SNAP)["totals"]["value"]
        self.assertEqual(portfolio_service.get_summary(self.SNAP)["total_value"], positions_total)
        self.assertEqual(sum(a["value"] for a in portfolio_service.get_asset_allocation(self.SNAP)), positions_total)
        self.assertEqual(sum(a["value"] for a in portfolio_service.get_by_account(self.SNAP)), positions_total)
        rvt = portfolio_service.get_retirement_vs_taxable(self.SNAP)
        self.assertAlmostEqual(rvt["retirement_total"] + rvt["taxable_total"] + rvt["unknown_total"], positions_total)

    def test_unknown_account_type_is_not_counted_as_taxable(self):
        rvt = portfolio_service.get_retirement_vs_taxable(self.SNAP)
        self.assertEqual(rvt["retirement_total"], 530)
        self.assertEqual(rvt["taxable_total"], 1150)
        self.assertEqual(rvt["unknown_total"], 1000)

    def test_allocation_uses_position_categories(self):
        names = {a["asset_class"] for a in portfolio_service.get_asset_allocation(self.SNAP)}
        self.assertEqual(names, {"US Equity", "Cash", "Unclassified"})

    def test_comparison_is_like_for_like(self):
        # 2026-01-31 only has "Brokerage" (1050); 2026-02-28 also has IRA and a combined export.
        comp = portfolio_service.get_comparison(self.SNAP, "2026-01-31")
        cov = comp["coverage"]
        self.assertEqual(comp["previous_total"], 1050)
        self.assertEqual(comp["current_total"], 1150)          # Brokerage only, not the 2,680 total
        self.assertEqual(comp["change"], 100)
        self.assertEqual(cov["accounts_compared"], 1)
        self.assertFalse(cov["complete"])
        self.assertEqual(cov["all_current_total"], 2680)
        self.assertEqual(sorted(cov["only_in_current"]), ["Combined export", "X · IRA"])  # label = bank · account
        self.assertEqual(cov["only_in_previous"], [])
        self.assertEqual(sum(c["change"] for c in comp["by_asset_class"]), comp["change"])
        self.assertIn("Cash", {c["asset_class"] for c in comp["by_asset_class"]})

    def test_comparison_complete_when_same_accounts(self):
        comp = portfolio_service.get_comparison(self.SNAP, self.SNAP)
        self.assertTrue(comp["coverage"]["complete"])
        self.assertEqual(comp["change"], 0)



class FreshnessAndConcentration(unittest.TestCase):
    SNAP = "2029-06-30"

    @classmethod
    def setUpClass(cls):
        d = ROOT / cls.SNAP
        d.mkdir(parents=True, exist_ok=True)
        rows = [
            # account, type, ticker, desc, class, value, source_file
            ("Fresh", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 600, "site page 2029-06-30"),
            ("Fresh", "Taxable", "CASH", "Cash", "Cash", 200, "site page 2029-06-30"),
            ("Old", "Roth IRA", "VOO", "S&P 500 ETF", "US Equity", 100, "carried forward from 2029-06-01 (not rechecked)"),
            ("Old", "Roth IRA", "AAA", "Single stock", "US Equity", 50, "carried forward from 2029-06-01 (not rechecked)"),
            ("Chase-like", "Taxable", "BBB", "Another stock", "US Equity", 50, "raw/export.csv"),
        ]
        body = "".join(f"{cls.SNAP},X,{a},,{t},,{tk},{ds},{ac},,,{v},,{src}\n" for a, t, tk, ds, ac, v, src in rows)
        (d / "positions.csv").write_text(HEADER + body)

    @classmethod
    def tearDownClass(cls):
        d = ROOT / cls.SNAP
        for f in d.iterdir():
            f.unlink()
        d.rmdir()

    def test_stale_account_is_flagged(self):
        fr = positions_service.get_positions(self.SNAP)["freshness"]
        self.assertEqual([(f["account"], f["as_of"], f["days_old"]) for f in fr], [("Old", "2029-06-01", 29)])

    def test_allowances_from_manifest(self):
        import json
        from backend.app.config import DATA_DIR
        path = DATA_DIR / "collection_manifest.json"
        self.assertFalse(path.exists())
        path.write_text(json.dumps({"investments": [
            {"institution": "X", "last4": "", "account": "Old", "max_data_lag_days": 30},
        ]}))
        try:
            # 'Old' is 29 days stale but within its 30-day allowance, so it is no longer flagged
            self.assertEqual(positions_service.get_positions(self.SNAP)["freshness"], [])
            path.write_text(json.dumps({"investments": [
                {"institution": "X", "last4": "", "account": "Old", "max_data_lag_days": 5, "status": "deferred", "note": "skipped"},
            ]}))
            fr = positions_service.get_positions(self.SNAP)["freshness"]
            self.assertEqual([(f["account"], f["deferred"], f["note"]) for f in fr], [("Old", True, "skipped")])
        finally:
            path.unlink()

    def test_concentration_consolidates_by_ticker_and_skips_cash(self):
        c = positions_service.get_concentration(self.SNAP, top=3)
        self.assertEqual(c["total_value"], 1000)
        first = c["items"][0]
        self.assertEqual((first["ticker"], first["value"], first["accounts"]), ("VOO", 700, 2))   # 600 + 100 across accounts
        self.assertAlmostEqual(first["pct_of_total"], 70.0)
        self.assertNotIn("CASH", [i["ticker"] for i in c["items"]])
        self.assertEqual(len(c["items"]), 3)



    def test_cash_location_by_bucket_and_account(self):
        c = positions_service.get_cash_location(self.SNAP)
        self.assertEqual(c["cash_total"], 200)
        taxable = next(b for b in c["buckets"] if b["bucket"] == "Taxable")
        self.assertEqual((taxable["cash"], taxable["total"]), (200, 850))
        retirement = next(b for b in c["buckets"] if b["bucket"] == "Retirement")
        self.assertEqual(retirement["cash"], 0)
        # every account is listed, biggest cash first; accounts without cash show 0%
        self.assertEqual([(a["account"], a["pct"]) for a in c["accounts"]],
                         [("Fresh", 25.0), ("Old", 0.0), ("Chase-like", 0.0)])  # ties: larger account first


class Household(unittest.TestCase):
    def test_last_complete_month(self):
        months = ["2026-09-01", "2026-10-01", "2026-11-01"]
        self.assertEqual(household_service.last_complete_month(date(2026, 11, 6), months), "2026-10-01")
        self.assertEqual(household_service.last_complete_month(date(2026, 11, 28), months), "2026-11-01")
        self.assertIsNone(household_service.last_complete_month(date(2026, 11, 6), ["2026-11-01"]))
        self.assertIsNone(household_service.last_complete_month(date(2026, 11, 6), []))

    def test_window_metrics(self):
        m = household_service.window_metrics([{"income": 1000, "spending": 600}, {"income": 1000, "spending": 1400}])
        self.assertEqual((m["income"], m["spending"], m["net"], m["months"]), (2000, 2000, 0, 2))
        self.assertEqual(m["savings_rate"], 0.0)
        self.assertEqual(m["avg_monthly_spending"], 1000)
        self.assertIsNone(household_service.window_metrics([{"income": 0, "spending": 50}])["savings_rate"])

    def test_net_worth_never_guesses_a_missing_home(self):
        snap = "2031-01-31"
        write_snapshot(snap, [("Brokerage", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 800, 700),
                              ("Brokerage", "Taxable", "CASH", "Cash", "Cash", 200, 200),
                              ("IRA", "Roth IRA", "VTI", "Total Market", "US Equity", 500, 400)])
        data = Path(_TMP.name)
        files = {"balances.json": {"2031-01-20": {"Checking": 300}, "2031-01-30": {"Checking": 350, "Savings": 150}},
                 "liabilities.json": {"items": [{"name": "Loan", "principal_balance": 400.0}, {"name": "Lease", "principal_balance": None}]}}
        for name, content in files.items():
            (data / name).write_text(json.dumps(content))
        try:
            h = household_service.get_household()
            self.assertEqual(h["snapshot"], snap)
            self.assertEqual(h["assets"]["investments"]["total"], 1500)
            self.assertEqual(h["assets"]["bank_cash"]["total"], 500)                 # latest balance per account: 350 + 150
            self.assertEqual(h["liabilities"]["total"], 400)                          # a lease with no principal adds nothing
            self.assertEqual(h["net_worth"]["financial_net_of_debt"], 1500 + 500 - 400)
            self.assertIsNone(h["net_worth"]["including_home"])                       # no home value, so none reported
            self.assertEqual(h["liquidity"]["taxable_cash"], 200)
            self.assertTrue(any("home value" in g for g in h["gaps"]))
            # once a home value exists it is included
            (data / "household.json").write_text(json.dumps({"home_value": {"value": 1000, "as_of": "2031-01-01", "source": "test"}}))
            self.assertEqual(household_service.get_household()["net_worth"]["including_home"], 1500 + 500 + 1000 - 400)
        finally:
            for name in ("balances.json", "liabilities.json", "household.json"):
                (data / name).unlink(missing_ok=True)
            d = ROOT / snap
            for f in d.iterdir():
                f.unlink()
            d.rmdir()



class TargetDrift(unittest.TestCase):
    VALUES = {"US Equity": 500.0, "International Equity": 100.0, "Fixed Income": 200.0, "Cash": 200.0}

    def test_groups_exclusions_and_band(self):
        cfg = {"exclude": ["Cash"], "band_points": 5,
               "groups": {"Equity": ["US Equity", "International Equity"], "Bonds": ["Fixed Income"]},
               "targets": {"Equity": 70, "Bonds": 30}}
        r = target_service.compute_drift(self.VALUES, cfg)
        self.assertEqual(r["total"], 800)                          # cash excluded
        eq = next(x for x in r["rows"] if x["group"] == "Equity")
        self.assertAlmostEqual(eq["pct"], 75.0)
        self.assertAlmostEqual(eq["drift_points"], 5.0)
        self.assertEqual(eq["status"], "within band")             # exactly at the band edge
        self.assertAlmostEqual(eq["value_vs_target"], 600 - 0.70 * 800)
        self.assertEqual(r["warnings"], [])

    def test_dollars_split_by_bucket(self):
        by_type = {"Taxable": {"US Equity": 300.0, "Cash": 50.0},
                   "Retirement": {"US Equity": 200.0, "International Equity": 100.0, "Fixed Income": 200.0, "Cash": 150.0}}
        cfg = {"exclude": ["Cash"], "groups": {"Equity": ["US Equity", "International Equity"]},
               "targets": {"Equity": 75, "Fixed Income": 25}}
        r = target_service.compute_drift(self.VALUES, cfg, by_type)
        eq = next(x for x in r["rows"] if x["group"] == "Equity")
        self.assertEqual(eq["by_bucket"], {"Taxable": 300.0, "Retirement": 300.0})
        self.assertEqual(sum(eq["by_bucket"].values()), eq["value"])        # splits add up to the group value
        self.assertEqual(r["buckets"], ["Taxable", "Retirement"])
        self.assertEqual(r["totals_by_bucket"], {"Taxable": 300.0, "Retirement": 500.0})  # cash excluded
        self.assertEqual(sum(r["totals_by_bucket"].values()), r["total"])

    def test_over_under_and_untargeted(self):
        r = target_service.compute_drift(self.VALUES, {"targets": {"US Equity": 40, "Fixed Income": 40, "Cash": 20}, "band_points": 2})
        by = {x["group"]: x for x in r["rows"]}
        self.assertEqual(by["US Equity"]["status"], "over")        # 50% vs 40%
        self.assertEqual(by["Fixed Income"]["status"], "under")    # 20% vs 40%
        self.assertEqual(by["International Equity"]["status"], "no target")
        self.assertIsNone(by["International Equity"]["drift_points"])

    def test_warns_when_targets_do_not_add_to_100(self):
        r = target_service.compute_drift(self.VALUES, {"targets": {"US Equity": 60, "Fixed Income": 30}})
        self.assertTrue(any("90" in w for w in r["warnings"]))

    def test_not_configured_without_a_file(self):
        (Path(_TMP.name) / "target_allocation.json").unlink(missing_ok=True)
        write_snapshot("2032-01-31", [("Brokerage", "Taxable", "VOO", "S&P 500 ETF", "US Equity", 1000, 900)])
        try:
            self.assertEqual(target_service.get_drift("2032-01-31"), {"configured": False, "snapshot": "2032-01-31"})
        finally:
            d = ROOT / "2032-01-31"
            for f in d.iterdir():
                f.unlink()
            d.rmdir()



class TargetSaving(unittest.TestCase):
    GOOD = {"as_of": "2027-01-15", "source": "Agreed with advisor, notes dated 2027-01-15", "band_points": 5,
            "exclude": ["Cash"], "groups": {"Equity": ["US Equity", "International Equity"], "Bonds": ["Fixed Income"]},
            "targets": {"Equity": 70, "Bonds": 30}}

    def tearDown(self):
        (Path(_TMP.name) / "target_allocation.json").unlink(missing_ok=True)

    def test_valid_target_is_saved_and_read_back(self):
        saved = target_service.save_target(dict(self.GOOD))
        self.assertEqual(saved["targets"], {"Equity": 70.0, "Bonds": 30.0})
        self.assertEqual(target_service.read_target()["source"], self.GOOD["source"])
        self.assertTrue((Path(_TMP.name) / "target_allocation.json").exists())
        self.assertEqual([p.name for p in Path(_TMP.name).glob("*.tmp")], [])      # no stray temp files

    def test_rejects_bad_targets_without_writing(self):
        cases = [
            ({"targets": {"Equity": 60, "Bonds": 30}}, "add up"),
            ({"source": "  "}, "who agreed"),
            ({"as_of": "soon"}, "date"),
            ({"groups": {"Equity": ["US Equity", "Nope"], "Bonds": ["Fixed Income"]}}, "Unknown category"),
            ({"groups": {"Equity": ["US Equity", "International Equity"], "Bonds": ["US Equity"]}}, "two groups"),
            ({"targets": {"Equity": 70, "Bonds": 20, "Gold": 10}}, "not a group"),
            ({"targets": {"Equity": 130, "Bonds": -30}}, "between 0 and 100"),
        ]
        for change, expect in cases:
            cfg = dict(self.GOOD); cfg.update(change)
            with self.assertRaises(ValueError) as ctx:
                target_service.save_target(cfg)
            self.assertTrue(any(expect in m for m in ctx.exception.args[0]), (expect, ctx.exception.args[0]))
        self.assertIsNone(target_service.read_target())                              # nothing was written

    def test_delete_removes_the_target(self):
        target_service.save_target(dict(self.GOOD))
        self.assertTrue(target_service.delete_target())
        self.assertFalse(target_service.delete_target())
        self.assertIsNone(target_service.read_target())


if __name__ == "__main__":
    unittest.main()
