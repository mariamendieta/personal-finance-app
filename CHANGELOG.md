# Changelog

Notable changes to the app. Newest first. Add an entry when you ship a user-visible change or a meaningful refactor. Dates are when the change landed on `main`.

## Unreleased

- Investments Dashboard: the snapshot comparison cards (vs prior snapshot, prior month, YTD) and the "Portfolio Changes Over Time" table now compare **like for like**: only accounts present in both snapshots, matched the same way the Returns tab does (including `account_aliases.json`). Before, they added up every account in each snapshot, so a snapshot covering more accounts looked like growth (e.g. +26% against a partial snapshot). Each card says how many accounts it covers, the table lists accounts left out, and the change still includes deposits and withdrawals (use Returns for performance). `GET /api/portfolio/compare` gains a `coverage` object. The account-matching code moved to a shared `account_matching.py`.
- Investments: **every dashboard now reads the same granular positions data** (`positions.csv` per snapshot), so Dashboard, Positions, Returns and the chat assistant can no longer disagree. The Dashboard's allocation pie, comparison and Retirement vs Taxable table use position categories (Cash, Fixed Income, US Equity, ...; "Unknown" is now "Unclassified"), and accounts of unknown type (e.g. a combined export) get their own "Unknown type" column instead of being counted as Taxable. International fixed income counts as Fixed Income and gold as Alternatives. New `scripts/convert_snapshots_to_positions.py` converts existing snapshots to `positions.csv` (checked against the legacy totals; originals untouched). `portfolio.py` (demo copy) reads `positions.csv` too, so the Excel report matches, with the same Unknown column. The legacy loader now lives in `holdings_loader.py`.
- Demo pipeline copy (`Demo/cashflow.py`): removed two file-routing rules that matched real card-number suffixes. The demo data does not use them; the private pipeline copy keeps its own rules.
- Account lists (the Accounts on File and Investment Accounts tables on Instructions, and the upload slots on Investments > Add Data) are no longer hard-coded in the frontend. They are served by new `GET /api/accounts/instructions` from `account_instructions.json` in the data directory, so real account names stay in the private data repo. Demo mode reads `Demo/account_instructions.json`. The backend's built-in production account list is now empty (the data directory's `accounts.json` is the source). **Requires `account_instructions.json` in the data directory**, otherwise those lists are blank.
- Investments: new **Positions** tab. Every position shows account, account type (Taxable / Roth IRA / Traditional IRA / 401k), tax bucket (Retirement / Taxable / Unknown) and position category (Cash, Fixed Income, US Equity, International Equity, Real Estate, Crypto, Alternatives, Other, Unclassified). View grouped with drill-down (Category › Account type › Account, and other orderings) or as a flat sortable list, filter by bucket / type / category / search, and download the filtered rows as CSV. Reads `<snapshot>/positions.csv` when present, otherwise the older holdings loader. Money market funds and bank sweeps count as Cash; crypto ETFs as Crypto; household-specific overrides go in `position_category_overrides.json` in the data directory. A data-quality banner shows money in unknown account types or unclassified positions, and per-account differences from `account-balances.csv`. New endpoint `GET /api/positions`.
- Investments: new **Returns** tab (`GET /api/returns?window=ytd|prev|all`). Time-weighted returns for household, Retirement vs Taxable and each account, using Modified Dietz between snapshots chained over the window, with a start + contributions + market gain = end bridge and a growth-of-100 chart. Needs `flows.csv` (date, account, type, amount; positive = money in) in each snapshot folder; where it is missing only the change in value is shown, never a guessed return. Only accounts present in both snapshots of a period are counted, and omissions are listed as warnings. Optional `account_aliases.json` in the data directory maps renamed accounts across snapshots. Position-level period returns are not shown (needs trade data).
- First unit tests: `python3 -m unittest backend.tests.test_returns` (Modified Dietz maths, categories, end-to-end on made-up snapshots).
- Cash Flow dashboard: added an "All" option to the Time Period selector. It requests the backend maximum of 60 months, which returns every month on file since the backend filters by cutoff date.
- Add Data (Cash Flow upload) tab: file inputs now accept multiple files per account (appended, not replaced) with per-file remove buttons before saving, plus a new "Already Saved This Month" panel listing files already on disk for the month with their own delete buttons. Backend adds `GET /api/upload/cashflow/list` and `DELETE /api/upload/cashflow/file`. Multiple files for the same account now get distinct filenames on save (`_2`, `_3`, ...) instead of overwriting each other.
- Add Data tab: added a Month picker so past months can be backfilled, not just the current one. Options are sourced from a new `GET /api/upload/cashflow/months` endpoint that lists the real folders already on disk (resolving both the current `YYYY-MM_Mon` naming convention and the older `MonYY` short form), so a selection always points at the actual existing folder for that month instead of risking a second, disconnected folder with a guessed name.
- New Coverage tab on the Cash Flow page: a grid of every account cashflow.py has ever recognized (including untracked cards not yet in `accounts.json`) against every calendar month that actually has a transaction dated that month — computed from real parsed transaction dates, not from which folder a file happens to sit in (uploads commonly lag a month or more, so a file in e.g. "Nov26" often holds October-or-earlier data; grouping by folder name would have misreported that as November coverage). Backed by a new `GET /api/upload/cashflow/coverage` endpoint.
- Coverage tab: added a "Not used" checkbox per account to mark cards/accounts that have been retired, so their missing months stop showing up as gaps — they're collapsed into a separate, dimmed subsection instead. Backed by a new `PUT /api/upload/cashflow/coverage/ignore` endpoint and a `coverage_ignored.json` data file.
- Add Data tab: "Already Saved This Month" now shows each file's actual parsed transaction date range next to its name (e.g. `September2026_0998.csv (2026-08-19 – 2026-09-11)`), so it's clear at a glance what a file really covers instead of having to infer it from the filename or which folder it's sitting in.
- Cash Flow dashboard: the Time Period selector (YTD / last month / 3mo / 6mo / 12mo) now controls the summary cards and the main charts (Monthly Outflows, Income by Source, Net Income), not just the detail tables below. Previously those were hardcoded to a fixed 12-month window regardless of the selector.
- The household pipeline scripts moved out of this public repo into the private woffieta-data repo; `Production/` is no longer tracked. `Demo/` scripts scrubbed of household-specific rules (demo output unchanged except the car-lease subcategory label). Household vendor names now load from the private `classification_overrides.json` (`vendor_rules`). Added a public-repo denylist check (`scripts/check-public-denylist.sh`, hooks in `.githooks/`).
- Added contributor/agent docs: `CLAUDE.md`, `dev/ARCHITECTURE.md`, `dev/OBJECTIVE.md`, and this changelog.

## 2026-07-06

- Shrunk the Unclassified bucket: 15 new CATEGORY_RULES patterns in `Production/cashflow.py` for the known 2026 leftovers (BoA fee descriptors, Speedway / Premium Parking, TSA PreCheck / onboard wi-fi, the May Spain-trip tail, Prime Video / GoDaddy / Google-guitar subscriptions, AMZNPharma, plus 7 Scott-decided judgment calls: BIG 5 → Fitness & Healthcare, Office Depot + Bookish → Shopping, SJC Mi Casa → Travel, Duane's Garden Patch → House & Maintenance, USPS → Fees & Bank Charges, DeLaurenti → Restaurants). 2026 Unclassified YTD drops $3,796 → $2,434; the remainder is all Venmo, which has no recipient in the CSV description and is handled via the monthly Unclassified review + `transaction_notes.json`. Also moved the dead `\bHM ES\b` Shopping pattern to Travel (its word boundary never matched the store-numbered `HM ES0200` form). Production only: Demo's rule block has already diverged and its synthetic data has none of these merchants.
- `refresh_forecast_sheet.py`: House row 30 desc-filter extended to cover a second house helper; row renamed in the Sheet's Monthly + Map tabs.
- Add `Production/refresh_forecast_sheet.py` — writes one closed month of pipeline actuals + SoFi balances into the Woffieta Forecast Google Sheet (run after cashflow.py; see woffieta-data/Forecast/requirements.md).

## 2026-04-22

- Investment metrics added; Luthien-expense reclassification rule; instructions page updates.

## 2026-04-16

- Category filtering and tier organization in the cash-flow view; Work Travel / Luthien transaction classification.

## 2026-03-19

- Restructured the repo as `personal-finance-app` (code) with a separate private data repo.
- New card parsers and improved transaction classification; transaction notes.

## 2026-03-18

- Initial React + Next.js frontend and FastAPI backend; action items; brand colors.

## 2026-03-10

- Initial finance dashboard with code and demo data; sidebar nav, time-period filter, features backlog.
