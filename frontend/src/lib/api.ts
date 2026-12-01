const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function fetchAPI<T>(path: string, params?: Record<string, string | number>): Promise<T> {
  const url = new URL(path, API_BASE);
  if (params) {
    Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, String(v)));
  }
  const res = await fetch(url.toString());
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

export interface AppConfig {
  family_name: string;
  is_demo: boolean;
  data_mode: string;
  brand: Record<string, string>;
  brand_palette: string[];
}

export interface CashFlowSummary {
  total_income: number;
  total_spending: number;
  net_income: number;
  months_available: string[];
  include_luthien?: boolean;
  luthien_excluded?: number;
}

export interface MonthlyExpense {
  month: string;
  display_category: string;
  amount: number;
  color: string;
  breakdown: { category: string; amount: number }[];
}

export interface MonthlyIncome {
  month: string;
  subcategory: string;
  amount: number;
}

export interface NetIncomeMonth {
  month: string;
  income: number;
  spending: number;
  net: number;
  cumulative: number;
}

export interface CategorySpending {
  category: string;
  total: number;
  percent: number;
}

export interface SubcategorySpending {
  subcategory: string;
  total: number;
  percent: number;
}

export interface SubcategoryVendor {
  vendor: string;
  total: number;
  count: number;
}

export interface VendorSpending {
  vendor: string;
  total: number;
  percent: number;
}

export interface AssetAllocation {
  asset_class: string;
  value: number;
  percent: number;
}

export interface AccountHolding {
  account: string;
  account_label?: string;
  institution?: string;
  owner?: string;
  account_type: string;
  value: number;
  cost: number;
  unrealized_gl: number;
  gl_pct: number;
  pct_of_portfolio: number;
}

export interface RetirementVsTaxableRow {
  asset_class: string;
  retirement: number;
  pct_retirement: number;
  taxable: number;
  pct_taxable: number;
  unknown: number;
  pct_unknown: number;
  total: number;
  pct_portfolio: number;
}

export interface RetirementVsTaxable {
  rows: RetirementVsTaxableRow[];
  retirement_total: number;
  taxable_total: number;
  unknown_total: number;
  total: number;
}

export interface ComparisonAssetClass {
  asset_class: string;
  previous: number;
  current: number;
  change: number;
  change_pct: number;
}

export interface PortfolioComparison {
  current_snapshot: string;
  previous_snapshot: string;
  current_total: number;
  previous_total: number;
  change: number;
  pct_change: number;
  by_asset_class: ComparisonAssetClass[];
  // Totals above cover only accounts present in both snapshots.
  coverage: {
    accounts_compared: number;
    accounts_current: number;
    accounts_previous: number;
    complete: boolean;
    all_current_total: number;
    all_previous_total: number;
    only_in_current: string[];
    only_in_previous: string[];
  };
}

export interface PositionRow {
  account: string;
  institution?: string;
  owner?: string;
  last4?: string;
  account_label?: string;
  account_type: string;
  tax_bucket: string;
  position_category: string;
  asset_class: string;
  ticker: string;
  description: string;
  quantity: number | null;
  price: number | null;
  value: number;
  cost: number | null;
  unrealized_gl: number | null;
  source_file?: string;
}

export interface ConcentrationItem {
  ticker: string;
  description: string;
  value: number;
  pct_of_total: number;
  accounts: number;
  category: string;
}

export interface CashLocationRow {
  bucket: string;
  account?: string;
  account_label?: string;
  institution?: string;
  owner?: string;
  last4?: string;
  account_type?: string;
  cash: number;
  total: number;
  pct: number;
}

export interface CashLocation {
  snapshot: string;
  total_value: number;
  cash_total: number;
  cash_pct: number;
  buckets: CashLocationRow[];
  accounts: CashLocationRow[];
}

export interface Concentration {
  snapshot: string;
  total_value: number;
  items: ConcentrationItem[];
  top_pct: number;
}

export interface PositionsResponse {
  snapshot: string;
  source: "positions.csv" | "holdings";
  rows: PositionRow[];
  totals: { value: number; cost: number; unrealized_gl: number; count: number };
  quality: {
    unknown_account_type_value: number;
    unclassified_value: number;
    missing_cost_count: number;
    total_value: number;
  };
  reconciliation: { account: string; positions_total: number; balance: number | null; difference: number | null; tolerance?: number | null }[] | null;
  freshness: { account: string; as_of: string; days_old: number; value: number; deferred?: boolean; note?: string }[];
  categories: string[];
  account_types: string[];
}

export interface ReturnsSummary {
  start_value: number;
  end_value: number;
  value_change: number;
  coverage_complete: boolean;
  net_flows: number | null;
  gain: number | null;
  return_pct: number | null;
  periods_included: number;
  periods_total: number;
  accounts_in_latest?: number;
  accounts_counted?: number;
}

export interface ReturnsResponse {
  window: string;
  start_snapshot: string | null;
  end_snapshot: string;
  periods: { start: string; end: string; days: number; flows_known: boolean }[];
  household: ReturnsSummary | null;
  buckets: (ReturnsSummary & { bucket: string })[];
  accounts: (ReturnsSummary & { account: string; account_label?: string; institution?: string; owner?: string; account_type: string; bucket: string; partial: boolean })[];
  series: { date: string; household: number | null; retirement: number | null; taxable: number | null }[];
  warnings: string[];
}

export interface AccountInstructions {
  accounts: { name: string; type: string; owner: string; format: string; notes: string }[];
  investment_accounts: { name: string; type: string; owner: string; notes: string }[];
  portfolio_files: { label: string; filename: string }[];
}

export interface HouseholdWindow {
  months: number;
  income: number;
  spending: number;
  net: number;
  savings_rate: number | null;
  avg_monthly_spending: number;
}

export interface Household {
  snapshot: string | null;
  assets: {
    investments: { snapshot: string | null; total: number; retirement: number; taxable: number; unknown: number; cash_in_taxable_accounts: number };
    bank_cash: { total: number; accounts: { account: string; balance: number; as_of: string; days_old: number }[] };
    home: { value: number; as_of: string | null; source: string } | null;
  };
  liabilities: { total: number; items: { name: string; institution?: string; last4?: string; principal_balance: number | null; amount_due?: number; payment_due_date?: string; note?: string }[] };
  net_worth: { financial_assets: number; debt: number; financial_net_of_debt: number; including_home: number | null };
  cashflow: { last_complete_month: string | null; latest_data_date: string | null; windows: Record<string, HouseholdWindow> };
  liquidity: { bank_cash: number; taxable_cash: number; liquid_total: number; avg_monthly_spending_6m: number; runway_months: number | null; runway_months_bank_only: number | null };
  gaps: string[];
}

export interface DriftRow {
  group: string;
  value: number;
  pct: number;
  target_pct: number | null;
  drift_points: number | null;
  value_vs_target: number | null;
  by_bucket?: Record<string, number>;
  status: "within band" | "over" | "under" | "no target";
}

export interface AllocationDrift {
  configured: boolean;
  snapshot: string;
  total?: number;
  band_points?: number;
  rows?: DriftRow[];
  buckets?: string[];
  totals_by_bucket?: Record<string, number>;
  warnings?: string[];
  as_of?: string | null;
  source?: string;
  excluded?: string[];
}

export interface TargetConfig {
  as_of: string;
  source: string;
  band_points: number;
  exclude: string[];
  groups: Record<string, string[]>;
  targets: Record<string, number>;
}

export interface TargetResponse {
  config: TargetConfig | null;
  categories: string[];
}

/** Thrown when the server rejects a target; `messages` are the reasons to show the user. */
export class TargetError extends Error {
  messages: string[];
  constructor(messages: string[]) {
    super(messages.join(" "));
    this.messages = messages;
  }
}

export interface Account {
  label: string;
  filePrefix: string;
  hidden: boolean;
}

export interface AccountsList {
  credit_cards: Account[];
  bank_accounts: Account[];
}

export interface SavedCashflowFile {
  filename: string;
  date_range: [string, string] | null;
}

export interface CoverageAccount {
  name: string;
  subfolder: "Credit Cards" | "Checking and Savings";
  ignored: boolean;
}

export interface CashflowCoverage {
  months: string[];
  accounts: CoverageAccount[];
  coverage: Record<string, string[]>;
}

async function postAPI<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

async function putAPI<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

async function deleteAPI<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "DELETE",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

// API functions
export const api = {
  getConfig: () => fetchAPI<AppConfig>("/api/config"),

  // Cash Flow
  getCashFlowSummary: (months = 12, include_luthien = false) => fetchAPI<CashFlowSummary>("/api/cashflow/summary", { months, include_luthien: String(include_luthien) }),
  getMonthlyExpenses: (months = 12, include_luthien = false) => fetchAPI<MonthlyExpense[]>("/api/cashflow/monthly-expenses", { months, include_luthien: String(include_luthien) }),
  getMonthlyIncome: (months = 12, include_luthien = false) => fetchAPI<MonthlyIncome[]>("/api/cashflow/monthly-income", { months, include_luthien: String(include_luthien) }),
  getNetIncome: (months = 12, include_luthien = false) => fetchAPI<NetIncomeMonth[]>("/api/cashflow/net-income", { months, include_luthien: String(include_luthien) }),
  getSpendingByCategory: (months = 12, include_luthien = false) => fetchAPI<CategorySpending[]>("/api/cashflow/spending-by-category", { months, include_luthien: String(include_luthien) }),
  getSubcategories: (category: string, months = 12, include_luthien = false) => fetchAPI<SubcategorySpending[]>("/api/cashflow/subcategories", { category, months, include_luthien: String(include_luthien) }),
  getSubcategoryVendors: (category: string, subcategory: string, months = 12, include_luthien = false) => fetchAPI<SubcategoryVendor[]>("/api/cashflow/subcategory-vendors", { category, subcategory, months, include_luthien: String(include_luthien) }),
  getTopVendors: (months = 12, limit = 10, include_luthien = false) => fetchAPI<VendorSpending[]>("/api/cashflow/top-vendors", { months, limit, include_luthien: String(include_luthien) }),

  // Portfolio
  getSnapshots: () => fetchAPI<string[]>("/api/portfolio/snapshots"),
  getPortfolioSummary: (snapshot: string) => fetchAPI<{ total_value: number; snapshot: string }>("/api/portfolio/summary", { snapshot }),
  getAssetAllocation: (snapshot: string) => fetchAPI<AssetAllocation[]>("/api/portfolio/asset-allocation", { snapshot }),
  getByAccount: (snapshot: string) => fetchAPI<AccountHolding[]>("/api/portfolio/by-account", { snapshot }),
  getRetirementVsTaxable: (snapshot: string) => fetchAPI<RetirementVsTaxable>("/api/portfolio/retirement-vs-taxable", { snapshot }),
  getComparison: (current: string, previous: string) => fetchAPI<PortfolioComparison>("/api/portfolio/compare", { current, previous }),

  getPositions: (snapshot: string) => fetchAPI<PositionsResponse>("/api/positions", { snapshot }),
  getCashLocation: (snapshot: string) => fetchAPI<CashLocation>("/api/positions/cash", { snapshot }),
  getConcentration: (snapshot: string, top = 10) => fetchAPI<Concentration>("/api/positions/concentration", { snapshot, top }),
  getReturns: (window: string, end: string) => fetchAPI<ReturnsResponse>("/api/returns", { window, end }),

  getTarget: () => fetchAPI<TargetResponse>("/api/portfolio/target"),
  saveTarget: async (cfg: TargetConfig) => {
    const res = await fetch(`${API_BASE}/api/portfolio/target`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cfg),
    });
    if (!res.ok) {
      const body = await res.json().catch(() => null);
      const detail = body?.detail;
      const msgs = Array.isArray(detail)
        ? detail.map((d: unknown) => (typeof d === "string" ? d : (d as { msg?: string }).msg ?? "Invalid value."))
        : ["Could not save the target."];
      throw new TargetError(msgs);
    }
    return res.json() as Promise<TargetResponse>;
  },
  deleteTarget: async () => {
    const res = await fetch(`${API_BASE}/api/portfolio/target`, { method: "DELETE" });
    if (!res.ok) throw new Error(`API error: ${res.status}`);
    return res.json() as Promise<{ deleted: boolean }>;
  },
  getDrift: (snapshot: string) => fetchAPI<AllocationDrift>("/api/portfolio/drift", { snapshot }),
  getHousehold: () => fetchAPI<Household>("/api/household"),
  getAccountInstructions: () => fetchAPI<AccountInstructions>("/api/accounts/instructions"),

  // Balances
  getBalances: (date: string) => fetchAPI<Record<string, number>>("/api/balances/", { date }),
  saveBalances: (date: string, balances: Record<string, number>) =>
    putAPI<Record<string, number>>("/api/balances/", { date, balances }),

  // Accounts
  getAccounts: () => fetchAPI<AccountsList>("/api/accounts/"),
  addAccount: (account_type: string, label: string, file_prefix: string) =>
    postAPI<AccountsList>("/api/accounts/", { account_type, label, file_prefix }),
  toggleAccount: (account_type: string, file_prefix: string, hidden: boolean) =>
    putAPI<AccountsList>("/api/accounts/toggle", { account_type, file_prefix, hidden }),

  // Cash Flow uploads (saved files on disk for a month)
  listCashflowMonths: () => fetchAPI<string[]>("/api/upload/cashflow/months"),
  listCashflowFiles: (month_folder: string) =>
    fetchAPI<{ "Credit Cards": SavedCashflowFile[]; "Checking and Savings": SavedCashflowFile[] }>("/api/upload/cashflow/list", { month_folder }),
  deleteCashflowFile: (month_folder: string, subfolder: string, filename: string) =>
    deleteAPI<{ deleted?: string; error?: string }>("/api/upload/cashflow/file", { month_folder, subfolder, filename }),
  getCashflowCoverage: () =>
    fetchAPI<CashflowCoverage>("/api/upload/cashflow/coverage"),
  setCoverageIgnored: (account_name: string, ignored: boolean) =>
    putAPI<{ ignored: string[] }>("/api/upload/cashflow/coverage/ignore", { account_name, ignored }),
};
