export type TransactionType = "income" | "expense";
export type GoalStatus = "active" | "completed" | "archived";

export interface CategoryRecord {
  id: string;
  user_id: string | null;
  name: string;
  kind: TransactionType;
  is_system: boolean;
  created_at: string;
  updated_at: string;
}

export interface CategoryListResponse {
  items: CategoryRecord[];
}

export interface TransactionRecord {
  id: string;
  user_id: string;
  category_id: string | null;
  category_name: string;
  type: TransactionType;
  amount: string;
  currency: string;
  description: string | null;
  source: string;
  occurred_at: string;
  created_at: string;
  updated_at: string;
}

export interface TransactionListResponse {
  items: TransactionRecord[];
  total: number;
  limit: number;
  offset: number;
}

export interface MonthlySummaryItem {
  month: string;
  income: string;
  expense: string;
  net: string;
}

export interface CategoryBreakdownItem {
  category_name: string;
  amount: string;
  percentage: string;
}

export interface FinanceDashboardResponse {
  currency: string;
  current_balance: string;
  total_income: string;
  total_expenses: string;
  monthly_summary: MonthlySummaryItem[];
  category_breakdown: CategoryBreakdownItem[];
  recent_transactions: TransactionRecord[];
}

export interface BudgetAllocationUtilization {
  id: string | null;
  category_name: string;
  percentage: string;
  allocated_amount: string;
  spent_amount: string;
  remaining_amount: string;
  percentage_used: string;
}

export interface BudgetRecord {
  id: string;
  user_id: string;
  name: string;
  total_amount: string;
  currency: string;
  period_start: string | null;
  period_end: string | null;
  is_active: boolean;
  spent_amount: string;
  remaining_amount: string;
  percentage_used: string;
  allocations: BudgetAllocationUtilization[];
  created_at: string;
  updated_at: string;
}

export interface BudgetListResponse {
  items: BudgetRecord[];
}

export interface GoalRecord {
  id: string;
  user_id: string;
  title: string;
  target_amount: string;
  current_amount: string;
  progress_percentage: string;
  currency: string;
  target_date: string | null;
  status: GoalStatus;
  created_at: string;
  updated_at: string;
}

export interface GoalListResponse {
  items: GoalRecord[];
}

export async function financeRequestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { cache: "no-store", ...init });
  if (response.status === 204) {
    return undefined as T;
  }
  const payload = (await response.json().catch(() => null)) as T | { detail?: string } | null;
  if (!response.ok) {
    throw new Error(
      payload && typeof payload === "object" && "detail" in payload
        ? (payload.detail ?? "Finance request failed.")
        : "Finance request failed.",
    );
  }
  return payload as T;
}

export function formatMoney(amount: string, currency: string): string {
  const numeric = Number(amount);
  if (!Number.isFinite(numeric)) {
    return `${currency} ${amount}`;
  }
  try {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: currency || "INR",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(numeric);
  } catch {
    return `${currency} ${numeric.toFixed(2)}`;
  }
}

export function isValidDecimalInput(value: string, { allowZero = false } = {}): boolean {
  const trimmed = value.trim();
  if (!/^\d+(?:\.\d{1,2})?$/.test(trimmed)) {
    return false;
  }
  const num = Number(trimmed);
  return allowZero ? num >= 0 : num > 0;
}

export interface FinanceAlertRecord {
  id: string;
  budget_id: string;
  budget_name: string;
  category_name: string;
  alert_type: "budget_exceeded" | "budget_warning" | "savings_shortfall";
  severity: "warning" | "critical";
  currency: string;
  allocated_amount: string;
  actual_amount: string;
  difference_amount: string;
  percentage_used: string;
  message: string;
  period_start: string | null;
  period_end: string | null;
}

export interface FinanceAlertsResponse {
  items: FinanceAlertRecord[];
}

export interface CsvColumnMapping {
  date_column?: string | null;
  description_column?: string | null;
  amount_column?: string | null;
  debit_column?: string | null;
  credit_column?: string | null;
  type_column?: string | null;
  category_column?: string | null;
  reference_column?: string | null;
}

export interface CsvPreviewRow {
  row_number: number;
  occurred_at: string;
  type: TransactionType;
  amount: string;
  currency: string;
  category_name: string;
  description: string;
  source_record_key: string;
  is_duplicate: boolean;
}

export interface CsvImportResponse {
  job_id: string | null;
  status: string;
  detected_headers: string[];
  suggested_mapping: CsvColumnMapping;
  total_rows: number;
  valid_rows: number;
  imported_rows: number;
  skipped_duplicates: number;
  skipped_invalid: number;
  total_income: string;
  total_expense: string;
  preview_rows: CsvPreviewRow[];
  errors: string[];
}
