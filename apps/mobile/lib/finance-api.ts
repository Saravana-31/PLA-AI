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

export interface BillExtractResponse {
  extracted_text: string;
  filename: string;
}

const REQUEST_TIMEOUT_MS = 15_000;

export function getFinanceApiBaseUrl(): string {
  const value = process.env.EXPO_PUBLIC_API_BASE_URL?.trim();
  if (!value) {
    throw new Error("Finance API is not configured. Set EXPO_PUBLIC_API_BASE_URL and restart.");
  }
  return value.replace(/\/+$/, "");
}

function mapHttpError(status: number, detail?: string): string {
  if (detail && detail.trim()) {
    return detail.trim();
  }
  switch (status) {
    case 400:
      return "Invalid finance request. Check your input values.";
    case 401:
      return "Your session has expired. Please sign in again.";
    case 403:
      return "You do not have permission to perform this action.";
    case 404:
      return "The requested finance record was not found.";
    case 409:
      return "This operation conflicts with an existing record.";
    default:
      return status >= 500
        ? "Finance service encountered a server error. Please try again."
        : "Finance request failed.";
  }
}

async function financeRequest<T>(
  accessToken: string,
  path: string,
  init?: RequestInit,
): Promise<T> {
  if (!accessToken) {
    throw new Error("Sign in to access your financial records.");
  }
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  let response: Response;
  try {
    response = await fetch(`${getFinanceApiBaseUrl()}/api/v1/finance${path}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${accessToken}`,
        ...(init?.body && !(init.body instanceof FormData)
          ? { "Content-Type": "application/json" }
          : {}),
        ...(init?.headers ?? {}),
      },
      signal: controller.signal,
    });
  } catch {
    if (controller.signal.aborted) {
      throw new Error("Finance request timed out. Check your connection and try again.");
    }
    throw new Error("Network error. Check that the PLA-AI backend is reachable.");
  } finally {
    clearTimeout(timeout);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const payload = (await response.json().catch(() => null)) as T | { detail?: string } | null;
  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? payload.detail
        : undefined;
    throw new Error(mapHttpError(response.status, detail));
  }
  if (payload === null || typeof payload !== "object") {
    throw new Error("Finance service returned an invalid response.");
  }
  return payload as T;
}

export function isValidDecimalInput(value: string, { allowZero = false } = {}): boolean {
  const trimmed = value.trim();
  if (!/^\d+(?:\.\d{1,2})?$/.test(trimmed)) {
    return false;
  }
  const num = Number(trimmed);
  return allowZero ? num >= 0 : num > 0;
}

export function formatMoney(amount: string, currency: string): string {
  const num = Number(amount);
  if (!Number.isFinite(num)) {
    return `${currency} ${amount}`;
  }
  try {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: currency || "INR",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(num);
  } catch {
    return `${currency} ${num.toFixed(2)}`;
  }
}

export function getFinanceDashboard(
  token: string,
  params?: { date_from?: string; date_to?: string; recent_limit?: number },
) {
  const qs = new URLSearchParams();
  if (params?.date_from) qs.set("date_from", params.date_from);
  if (params?.date_to) qs.set("date_to", params.date_to);
  if (params?.recent_limit) qs.set("recent_limit", String(params.recent_limit));
  const query = qs.toString();
  return financeRequest<FinanceDashboardResponse>(token, `/dashboard${query ? `?${query}` : ""}`);
}

export function listTransactions(
  token: string,
  params?: {
    limit?: number;
    offset?: number;
    type?: TransactionType;
    category_name?: string;
    date_from?: string;
    date_to?: string;
  },
) {
  const qs = new URLSearchParams();
  if (params?.limit !== undefined) qs.set("limit", String(params.limit));
  if (params?.offset !== undefined) qs.set("offset", String(params.offset));
  if (params?.type) qs.set("type", params.type);
  if (params?.category_name) qs.set("category_name", params.category_name);
  if (params?.date_from) qs.set("date_from", params.date_from);
  if (params?.date_to) qs.set("date_to", params.date_to);
  const query = qs.toString();
  return financeRequest<TransactionListResponse>(token, `/transactions${query ? `?${query}` : ""}`);
}

export function createTransaction(
  token: string,
  payload: {
    type: TransactionType;
    amount: string;
    currency: string;
    category_id?: string | null;
    category_name?: string | null;
    description?: string | null;
    occurred_at: string;
  },
) {
  return financeRequest<TransactionRecord>(token, "/transactions", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateTransaction(
  token: string,
  id: string,
  payload: Partial<{
    type: TransactionType;
    amount: string;
    currency: string;
    category_id: string | null;
    category_name: string | null;
    description: string | null;
    occurred_at: string;
  }>,
) {
  return financeRequest<TransactionRecord>(token, `/transactions/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteTransaction(token: string, id: string) {
  return financeRequest<void>(token, `/transactions/${id}`, { method: "DELETE" });
}

export function listBudgets(token: string) {
  return financeRequest<BudgetListResponse>(token, "/budgets");
}

export function createBudget(
  token: string,
  payload: {
    name: string;
    total_amount: string;
    currency: string;
    period_start?: string | null;
    period_end?: string | null;
    is_active?: boolean;
    allocations: { category_name: string; percentage: string }[];
  },
) {
  return financeRequest<BudgetRecord>(token, "/budgets", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateBudget(
  token: string,
  id: string,
  payload: Partial<{
    name: string;
    total_amount: string;
    period_start: string | null;
    period_end: string | null;
    is_active: boolean;
  }>,
) {
  return financeRequest<BudgetRecord>(token, `/budgets/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteBudget(token: string, id: string) {
  return financeRequest<void>(token, `/budgets/${id}`, { method: "DELETE" });
}

export function listGoals(token: string) {
  return financeRequest<GoalListResponse>(token, "/goals");
}

export function createGoal(
  token: string,
  payload: {
    title: string;
    target_amount: string;
    current_amount: string;
    currency: string;
    target_date?: string | null;
    status: GoalStatus;
  },
) {
  return financeRequest<GoalRecord>(token, "/goals", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateGoal(
  token: string,
  id: string,
  payload: Partial<{
    title: string;
    target_amount: string;
    current_amount: string;
    target_date: string | null;
    status: GoalStatus;
  }>,
) {
  return financeRequest<GoalRecord>(token, `/goals/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteGoal(token: string, id: string) {
  return financeRequest<void>(token, `/goals/${id}`, { method: "DELETE" });
}

export function listCategories(token: string) {
  return financeRequest<CategoryListResponse>(token, "/categories");
}

export function createCategory(
  token: string,
  payload: { name: string; kind: TransactionType },
) {
  return financeRequest<CategoryRecord>(token, "/categories", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateCategory(
  token: string,
  id: string,
  payload: { name?: string; kind?: TransactionType },
) {
  return financeRequest<CategoryRecord>(token, `/categories/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteCategory(token: string, id: string) {
  return financeRequest<void>(token, `/categories/${id}`, { method: "DELETE" });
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

export function getFinanceAlerts(token: string) {
  return financeRequest<FinanceAlertsResponse>(token, "/alerts");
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

export function importCsvStatement(
  token: string,
  payload: {
    csv_content: string;
    currency?: string;
    dry_run?: boolean;
    column_mapping?: CsvColumnMapping | null;
  },
) {
  return financeRequest<CsvImportResponse>(token, "/import/csv", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function importPdfStatement(
  token: string,
  file: { uri: string; name: string; type: string },
  options?: { currency?: string; dry_run?: boolean; password?: string },
): Promise<CsvImportResponse> {
  const formData = new FormData();
  const nativeFormData = formData as FormData & {
    append(name: string, value: { uri: string; name: string; type: string } | string): void;
  };
  nativeFormData.append("file", file);
  nativeFormData.append("currency", (options?.currency ?? "INR").trim().toUpperCase() || "INR");
  nativeFormData.append("dry_run", options?.dry_run ? "true" : "false");
  if (options?.password?.trim()) {
    nativeFormData.append("password", options.password.trim());
  }
  return financeMultipartRequest<CsvImportResponse>(token, "/import/pdf", formData);
}

export function extractBillFromFile(
  token: string,
  file: { uri: string; name: string; type: string },
): Promise<BillExtractResponse> {
  const formData = new FormData();
  const nativeFormData = formData as FormData & {
    append(name: string, value: { uri: string; name: string; type: string }): void;
  };
  nativeFormData.append("file", file);
  return financeMultipartRequest<BillExtractResponse>(token, "/bills/extract", formData);
}

function financeMultipartRequest<T>(
  accessToken: string,
  path: string,
  formData: FormData,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", `${getFinanceApiBaseUrl()}/api/v1/finance${path}`);
    request.setRequestHeader("Authorization", `Bearer ${accessToken}`);
    request.timeout = 120_000;
    request.onerror = () =>
      reject(new Error("Network error. Check that the PLA-AI backend is reachable."));
    request.ontimeout = () =>
      reject(new Error("Upload timed out. Check your connection and try again."));
    request.onload = () => {
      let payload: T | { detail?: string } | null;
      try {
        payload = JSON.parse(request.responseText) as T | { detail?: string };
      } catch {
        payload = null;
      }
      if (request.status < 200 || request.status >= 300) {
        const detail =
          payload && typeof payload === "object" && "detail" in payload
            ? payload.detail
            : undefined;
        reject(new Error(mapHttpError(request.status, detail)));
        return;
      }
      if (payload === null || typeof payload !== "object") {
        reject(new Error("Finance service returned an invalid response."));
        return;
      }
      resolve(payload as T);
    };
    request.send(formData);
  });
}
