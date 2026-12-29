import type { FinanceAlertRecord } from "./finance-api";

export type TaskStatus = "todo" | "in_progress" | "done" | "dismissed";
export type TaskPriority = "low" | "medium" | "high" | "urgent";
export type TaskCategory =
  | "general"
  | "bill_reminder"
  | "document_action"
  | "goal_followup"
  | "personal";
export type TaskSourceType = "manual" | "document" | "finance" | "assistant";

export interface TaskRecord {
  id: string;
  user_id: string;
  title: string;
  notes: string | null;
  status: TaskStatus;
  priority: TaskPriority;
  category: TaskCategory;
  due_date: string | null;
  source_type: TaskSourceType;
  source_document_id: string | null;
  source_excerpt: string | null;
  amount: string | null;
  currency: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskListResponse {
  items: TaskRecord[];
  total: number;
}

export interface DocumentExtractTasksResponse {
  document_id: string;
  document_title: string;
  extracted_count: number;
  items: TaskRecord[];
}

export interface TodayBriefingResponse {
  date: string;
  pending_memory_reviews: number;
  budget_alerts_count: number;
  budget_alerts: FinanceAlertRecord[];
  due_today_tasks: TaskRecord[];
  overdue_tasks: TaskRecord[];
  upcoming_tasks: TaskRecord[];
  open_tasks_count: number;
  summary_line: string;
}

export interface CompletedDocSummary {
  id: string;
  filename: string;
  status: string;
}

function getApiBaseUrl(): string {
  return (process.env.EXPO_PUBLIC_API_BASE_URL ?? "http://10.0.2.2:8000").replace(/\/+$/, "");
}

async function apiRequest<T>(token: string, url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (response.status === 204) {
    return undefined as T;
  }
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? String((payload as { detail: unknown }).detail)
        : `Request failed (${response.status}).`;
    throw new Error(detail);
  }
  return payload as T;
}

export function getTodayBriefing(token: string) {
  return apiRequest<TodayBriefingResponse>(token, `${getApiBaseUrl()}/api/v1/productivity/briefing`);
}

export function listTasks(token: string) {
  return apiRequest<TaskListResponse>(token, `${getApiBaseUrl()}/api/v1/productivity/tasks`);
}

export function createTask(
  token: string,
  payload: {
    title: string;
    category?: TaskCategory;
    priority?: TaskPriority;
    due_date?: string | null;
  },
) {
  return apiRequest<TaskRecord>(token, `${getApiBaseUrl()}/api/v1/productivity/tasks`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateTask(
  token: string,
  id: string,
  payload: Partial<{
    status: TaskStatus;
    title: string;
    priority: TaskPriority;
    category: TaskCategory;
    due_date: string | null;
  }>,
) {
  return apiRequest<TaskRecord>(token, `${getApiBaseUrl()}/api/v1/productivity/tasks/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteTask(token: string, id: string) {
  return apiRequest<void>(token, `${getApiBaseUrl()}/api/v1/productivity/tasks/${id}`, {
    method: "DELETE",
  });
}

export function extractTasksFromDocument(token: string, documentId: string) {
  return apiRequest<DocumentExtractTasksResponse>(
    token,
    `${getApiBaseUrl()}/api/v1/productivity/extract-from-document`,
    {
      method: "POST",
      body: JSON.stringify({ document_id: documentId }),
    },
  );
}

export async function listCompletedDocuments(token: string): Promise<CompletedDocSummary[]> {
  const res = await apiRequest<{ items?: CompletedDocSummary[] }>(
    token,
    `${getApiBaseUrl()}/api/v1/documents`,
  );
  return (res.items ?? []).filter((d) => d.status === "completed");
}
