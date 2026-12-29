"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { CheckCircle2, Circle, FileSearch, ListTodo, Plus, Trash2 } from "lucide-react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, Card, EmptyState, Input, LoadingIndicator } from "../ui";
import {
  productivityRequestJson,
  type DocumentExtractTasksResponse,
  type TaskCategory,
  type TaskListResponse,
  type TaskPriority,
  type TaskRecord,
  type TaskStatus,
} from "../../lib/productivity/types";

interface DocSummary {
  id: string;
  filename: string;
  status: string;
}

const CATEGORY_LABELS: Record<TaskCategory, string> = {
  general: "General",
  bill_reminder: "Bill Reminder",
  document_action: "Document Action",
  goal_followup: "Goal Follow-up",
  personal: "Personal",
};

export function ProductivityWorkspace() {
  const [tasks, setTasks] = useState<TaskRecord[]>([]);
  const [docs, setDocs] = useState<DocSummary[]>([]);
  const [selectedDocId, setSelectedDocId] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "open" | "done">("open");
  const [categoryFilter, setCategoryFilter] = useState<"all" | TaskCategory>("all");
  const [taskPage, setTaskPage] = useState(1);
  const TASKS_PER_PAGE = 10;

  const [title, setTitle] = useState("");
  const [category, setCategory] = useState<TaskCategory>("general");
  const [priority, setPriority] = useState<TaskPriority>("medium");
  const [dueDate, setDueDate] = useState("");

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [tasksRes, docsRes] = await Promise.all([
        productivityRequestJson<TaskListResponse>("/api/productivity/tasks"),
        fetch("/api/documents", { cache: "no-store" })
          .then((r) => (r.ok ? r.json() : { items: [] }))
          .catch(() => ({ items: [] })),
      ]);
      setTasks(tasksRes.items);
      const completedDocs = (Array.isArray(docsRes.items) ? docsRes.items : []).filter(
        (d: DocSummary) => d.status === "completed",
      );
      setDocs(completedDocs);
      if (completedDocs.length > 0 && !selectedDocId) {
        setSelectedDocId(completedDocs[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load productivity tasks.");
    } finally {
      setLoading(false);
    }
  }, [selectedDocId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleCreateTask(e: FormEvent) {
    e.preventDefault();
    if (!title.trim()) {
      setError("Enter a task title.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const created = await productivityRequestJson<TaskRecord>("/api/productivity/tasks", {
        method: "POST",
        body: JSON.stringify({
          title: title.trim(),
          category,
          priority,
          due_date: dueDate.trim() || null,
        }),
      });
      setTasks((prev) => [created, ...prev]);
      setTitle("");
      setDueDate("");
      setNotice("Task added.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create task.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleToggleDone(task: TaskRecord) {
    const nextStatus: TaskStatus = task.status === "done" ? "todo" : "done";
    try {
      const updated = await productivityRequestJson<TaskRecord>(
        `/api/productivity/tasks/${encodeURIComponent(task.id)}`,
        {
          method: "PATCH",
          body: JSON.stringify({ status: nextStatus }),
        },
      );
      setTasks((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update task.");
    }
  }

  async function handleDeleteTask(taskId: string) {
    try {
      await productivityRequestJson<void>(
        `/api/productivity/tasks/${encodeURIComponent(taskId)}`,
        { method: "DELETE" },
      );
      setTasks((prev) => prev.filter((t) => t.id !== taskId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete task.");
    }
  }

  async function handleExtractFromDocument() {
    if (!selectedDocId) return;
    setExtracting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await productivityRequestJson<DocumentExtractTasksResponse>(
        "/api/productivity/extract-from-document",
        {
          method: "POST",
          body: JSON.stringify({ document_id: selectedDocId }),
        },
      );
      if (res.extracted_count > 0) {
        setTasks((prev) => [...res.items, ...prev]);
        setNotice(
          `Extracted ${res.extracted_count} due date / action item${res.extracted_count === 1 ? "" : "s"} from "${res.document_title}".`,
        );
      } else {
        setNotice(`No new due dates or action items found in "${res.document_title}".`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Document extraction failed.");
    } finally {
      setExtracting(false);
    }
  }

  const filteredTasks = tasks.filter((t) => {
    if (statusFilter === "open" && (t.status === "done" || t.status === "dismissed")) return false;
    if (statusFilter === "done" && t.status !== "done") return false;
    if (categoryFilter !== "all" && t.category !== categoryFilter) return false;
    return true;
  });
  const totalTaskPages = Math.max(1, Math.ceil(filteredTasks.length / TASKS_PER_PAGE));
  const safeTaskPage = Math.min(taskPage, totalTaskPages);
  const pagedTasks = filteredTasks.slice(
    (safeTaskPage - 1) * TASKS_PER_PAGE,
    safeTaskPage * TASKS_PER_PAGE,
  );

  useEffect(() => {
    if (taskPage > totalTaskPages) {
      setTaskPage(totalTaskPages);
    }
  }, [taskPage, totalTaskPages]);

  return (
    <div className="pla-page-enter space-y-6">
      {error && (
        <Card>
          <p style={{ color: colors.error, fontSize: typography.body.fontSize }}>{error}</p>
        </Card>
      )}
      {notice && (
        <Card>
          <p style={{ color: colors.success, fontSize: typography.body.fontSize }}>{notice}</p>
        </Card>
      )}

      {/* Add Task + Extract from Document */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <form className="space-y-4" onSubmit={handleCreateTask}>
            <div className="flex items-center gap-2">
              <Plus size={18} color={colors.primary} />
              <h2
                style={{
                  color: colors.text,
                  fontSize: typography.heading3.fontSize,
                  fontWeight: typography.heading3.fontWeight,
                }}
              >
                New Task or Reminder
              </h2>
            </div>
            <Input
              label="Title"
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Pay electricity bill or Submit project report"
              value={title}
            />
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <label className="grid gap-1.5 text-xs" style={{ color: colors.muted }}>
                Category
                <select
                  onChange={(e) => setCategory(e.target.value as TaskCategory)}
                  style={{
                    backgroundColor: colors.surface,
                    color: colors.text,
                    borderColor: colors.border,
                    borderWidth: 1,
                    borderRadius: radius.md,
                    padding: "8px 10px",
                  }}
                  value={category}
                >
                  {Object.entries(CATEGORY_LABELS).map(([val, lbl]) => (
                    <option key={val} value={val}>
                      {lbl}
                    </option>
                  ))}
                </select>
              </label>
              <label className="grid gap-1.5 text-xs" style={{ color: colors.muted }}>
                Priority
                <select
                  onChange={(e) => setPriority(e.target.value as TaskPriority)}
                  style={{
                    backgroundColor: colors.surface,
                    color: colors.text,
                    borderColor: colors.border,
                    borderWidth: 1,
                    borderRadius: radius.md,
                    padding: "8px 10px",
                  }}
                  value={priority}
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="urgent">Urgent</option>
                </select>
              </label>
              <Input
                label="Due Date"
                onChange={(e) => setDueDate(e.target.value)}
                placeholder="YYYY-MM-DD"
                value={dueDate}
              />
            </div>
            <Button disabled={submitting} onPress={() => undefined} type="submit">
              {submitting ? "Adding..." : "Add Task"}
            </Button>
          </form>
        </Card>

        <Card className="lg:col-span-5">
          <div className="space-y-4">
            <div className="flex items-center gap-2">
              <FileSearch size={18} color={colors.accent} />
              <h2
                style={{
                  color: colors.text,
                  fontSize: typography.heading3.fontSize,
                  fontWeight: typography.heading3.fontWeight,
                }}
              >
                Extract from Document
              </h2>
            </div>
            <p className="text-xs leading-relaxed" style={{ color: colors.muted }}>
              Scan an uploaded PDF or TXT document for bill due dates, payment reminders, and
              action items.
            </p>
            {docs.length > 0 ? (
              <>
                <select
                  onChange={(e) => setSelectedDocId(e.target.value)}
                  style={{
                    width: "100%",
                    backgroundColor: colors.surface,
                    color: colors.text,
                    borderColor: colors.border,
                    borderWidth: 1,
                    borderRadius: radius.md,
                    padding: "10px",
                  }}
                  value={selectedDocId}
                >
                  {docs.map((doc) => (
                    <option key={doc.id} value={doc.id}>
                      {doc.filename}
                    </option>
                  ))}
                </select>
                <Button
                  disabled={extracting || !selectedDocId}
                  onPress={() => void handleExtractFromDocument()}
                  variant="secondary"
                >
                  {extracting ? "Scanning Document..." : "Extract Due Dates & Actions"}
                </Button>
              </>
            ) : (
              <p className="text-xs" style={{ color: colors.muted }}>
                Upload a PDF or TXT document in Documents first to extract action items.
              </p>
            )}
          </div>
        </Card>
      </div>

      {/* Filters + Task List */}
      <Card>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-2">
            {(["open", "done", "all"] as const).map((tab) => (
              <Button
                key={tab}
                onPress={() => {
                  setStatusFilter(tab);
                  setTaskPage(1);
                }}
                size="sm"
                variant={statusFilter === tab ? "primary" : "secondary"}
              >
                {tab === "open" ? "Open" : tab === "done" ? "Completed" : "All"}
              </Button>
            ))}
          </div>
          <select
            onChange={(e) => {
              setCategoryFilter(e.target.value as "all" | TaskCategory);
              setTaskPage(1);
            }}
            style={{
              backgroundColor: colors.surface,
              color: colors.text,
              borderColor: colors.border,
              borderWidth: 1,
              borderRadius: radius.md,
              padding: "6px 10px",
              fontSize: typography.caption.fontSize,
            }}
            value={categoryFilter}
          >
            <option value="all">All Categories</option>
            {Object.entries(CATEGORY_LABELS).map(([val, lbl]) => (
              <option key={val} value={val}>
                {lbl}
              </option>
            ))}
          </select>
        </div>

        {loading ? (
          <div className="flex items-center gap-3 py-6">
            <LoadingIndicator label="Loading tasks" size="sm" />
            <span style={{ color: colors.muted }}>Loading tasks...</span>
          </div>
        ) : filteredTasks.length === 0 ? (
          <EmptyState
            description="Add a task above or extract due dates and action items from your uploaded documents."
            icon={<ListTodo color={colors.primary} size={28} />}
            title="No tasks here"
          />
        ) : (
          <div style={{ display: "grid", gap: spacing.sm }}>
            {pagedTasks.map((task) => {
              const isDone = task.status === "done";
              return (
                <div
                  key={task.id}
                  style={{
                    display: "flex",
                    alignItems: "flex-start",
                    justifyContent: "space-between",
                    gap: spacing.md,
                    padding: spacing.md,
                    borderRadius: radius.md,
                    border: `1px solid ${colors.border}`,
                    backgroundColor: colors.surface,
                  }}
                >
                  <div className="flex items-start gap-3">
                    <button
                      aria-label={isDone ? "Mark task open" : "Mark task done"}
                      className="mt-0.5 cursor-pointer"
                      onClick={() => void handleToggleDone(task)}
                      type="button"
                    >
                      {isDone ? (
                        <CheckCircle2 color={colors.success} size={20} />
                      ) : (
                        <Circle color={colors.muted} size={20} />
                      )}
                    </button>
                    <div className="space-y-1">
                      <p
                        style={{
                          color: isDone ? colors.muted : colors.text,
                          textDecoration: isDone ? "line-through" : "none",
                          fontWeight: 600,
                        }}
                      >
                        {task.title}
                      </p>
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant="neutral">{CATEGORY_LABELS[task.category]}</Badge>
                        <Badge
                          variant={
                            task.priority === "urgent" || task.priority === "high"
                              ? "warning"
                              : "neutral"
                          }
                        >
                          {task.priority}
                        </Badge>
                        {task.due_date ? (
                          <Badge variant="info">{`Due ${task.due_date}`}</Badge>
                        ) : null}
                        {task.amount && task.currency ? (
                          <Badge variant="neutral">
                            {`${task.currency} ${task.amount}`}
                          </Badge>
                        ) : null}
                      </div>
                      {task.source_excerpt ? (
                        <p className="text-xs" style={{ color: colors.muted }}>
                          Source: &ldquo;{task.source_excerpt}&rdquo;
                        </p>
                      ) : null}
                    </div>
                  </div>
                  <button
                    aria-label="Delete task"
                    className="cursor-pointer p-1"
                    onClick={() => void handleDeleteTask(task.id)}
                    type="button"
                  >
                    <Trash2 color={colors.muted} size={16} />
                  </button>
                </div>
              );
            })}
            {totalTaskPages > 1 ? (
              <div className="flex items-center justify-between pt-2">
                <Button
                  disabled={safeTaskPage <= 1}
                  onPress={() => setTaskPage((p) => Math.max(1, p - 1))}
                  size="sm"
                  variant="secondary"
                >
                  Previous
                </Button>
                <span className="text-xs" style={{ color: colors.muted }}>
                  {`Page ${safeTaskPage} of ${totalTaskPages} (${filteredTasks.length} tasks)`}
                </span>
                <Button
                  disabled={safeTaskPage >= totalTaskPages}
                  onPress={() => setTaskPage((p) => Math.min(totalTaskPages, p + 1))}
                  size="sm"
                  variant="secondary"
                >
                  Next
                </Button>
              </div>
            ) : null}
          </div>
        )}
      </Card>
    </div>
  );
}
