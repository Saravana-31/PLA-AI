import type { FinanceAlertRecord } from "../finance/types";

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

export async function productivityRequestJson<T>(
  input: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(input, {
    ...init,
    cache: "no-store",
    headers: {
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
        : "Productivity request failed.";
    throw new Error(detail);
  }
  return payload as T;
}
