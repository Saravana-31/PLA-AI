import { useCallback, useEffect, useState } from "react";
import {
  Alert,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { CheckCircle2, Circle, FileSearch, ListTodo, Plus, Trash2 } from "lucide-react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { useAuth } from "../contexts/AuthContext";
import { Badge, Button, Card, EmptyState, Input, LoadingIndicator } from "../components/ui";
import { PageContainer } from "../components/layout/PageContainer";
import { PageHeading } from "../components/layout/PageHeading";
import {
  createTask,
  deleteTask,
  extractTasksFromDocument,
  listCompletedDocuments,
  listTasks,
  updateTask,
  type CompletedDocSummary,
  type TaskCategory,
  type TaskPriority,
  type TaskRecord,
} from "../lib/productivity-api";

const CATEGORY_OPTIONS: { id: TaskCategory; label: string }[] = [
  { id: "general", label: "General" },
  { id: "bill_reminder", label: "Bill" },
  { id: "document_action", label: "Doc Action" },
  { id: "personal", label: "Personal" },
];

export default function ProductivityScreen() {
  const { session } = useAuth();
  const token = session?.access_token ?? "";

  const [tasks, setTasks] = useState<TaskRecord[]>([]);
  const [docs, setDocs] = useState<CompletedDocSummary[]>([]);
  const [selectedDocId, setSelectedDocId] = useState("");
  const [statusFilter, setStatusFilter] = useState<"open" | "done" | "all">("open");
  const [taskPage, setTaskPage] = useState(1);
  const TASKS_PER_PAGE = 10;

  const [title, setTitle] = useState("");
  const [category, setCategory] = useState<TaskCategory>("general");
  const [priority, setPriority] = useState<TaskPriority>("medium");
  const [dueDate, setDueDate] = useState("");

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAll = useCallback(
    async (isRefresh = false) => {
      if (!token) return;
      if (isRefresh) setRefreshing(true);
      else setLoading(true);
      setError(null);
      try {
        const [taskRes, docItems] = await Promise.all([
          listTasks(token),
          listCompletedDocuments(token).catch(() => []),
        ]);
        setTasks(taskRes.items);
        setDocs(docItems);
        if (docItems.length > 0 && !selectedDocId) {
          setSelectedDocId(docItems[0].id);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load tasks.");
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [selectedDocId, token],
  );

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCreate = async () => {
    if (!title.trim()) {
      setError("Enter a task title.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const created = await createTask(token, {
        title: title.trim(),
        category,
        priority,
        due_date: dueDate.trim() || null,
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
  };

  const handleToggle = async (task: TaskRecord) => {
    try {
      const updated = await updateTask(token, task.id, {
        status: task.status === "done" ? "todo" : "done",
      });
      setTasks((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update task.");
    }
  };

  const handleDelete = (task: TaskRecord) => {
    Alert.alert("Delete task", `Delete "${task.title}"?`, [
      { text: "Cancel", style: "cancel" },
      {
        text: "Delete",
        style: "destructive",
        onPress: () => {
          void (async () => {
            try {
              await deleteTask(token, task.id);
              setTasks((prev) => prev.filter((t) => t.id !== task.id));
            } catch (err) {
              setError(err instanceof Error ? err.message : "Delete failed.");
            }
          })();
        },
      },
    ]);
  };

  const handleExtract = async () => {
    if (!selectedDocId) return;
    setExtracting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await extractTasksFromDocument(token, selectedDocId);
      if (res.extracted_count > 0) {
        setTasks((prev) => [...res.items, ...prev]);
        setNotice(`Extracted ${res.extracted_count} item(s) from "${res.document_title}".`);
      } else {
        setNotice(`No new due dates or action items found in "${res.document_title}".`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Extraction failed.");
    } finally {
      setExtracting(false);
    }
  };

  const filteredTasks = tasks.filter((t) => {
    if (statusFilter === "open") return t.status !== "done" && t.status !== "dismissed";
    if (statusFilter === "done") return t.status === "done";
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
    <KeyboardAvoidingView
      behavior={Platform.OS === "ios" ? "padding" : "height"}
      style={{ flex: 1, backgroundColor: colors.background }}
    >
      <PageContainer scrollable={false}>
        <ScrollView
          contentContainerStyle={styles.scrollContent}
          keyboardDismissMode="on-drag"
          keyboardShouldPersistTaps="handled"
          refreshControl={
            <RefreshControl
              onRefresh={() => void loadAll(true)}
              refreshing={refreshing}
              tintColor={colors.primary}
            />
          }
        >
          <PageHeading
            description="Daily tasks, bill due dates, and document action items"
            title="Productivity"
          />

          {error ? <Text style={styles.errorText}>{error}</Text> : null}
          {notice ? <Text style={styles.noticeText}>{notice}</Text> : null}

          <Card>
            <View style={styles.sectionHeader}>
              <Plus color={colors.primary} size={16} />
              <Text style={styles.cardTitle}>New Task or Reminder</Text>
            </View>
            <Input
              label="Title"
              onChangeText={setTitle}
              placeholder="e.g. Pay internet bill"
              value={title}
            />
            <View style={styles.chipRow}>
              {CATEGORY_OPTIONS.map((opt) => (
                <Pressable
                  key={opt.id}
                  onPress={() => setCategory(opt.id)}
                  style={[styles.chip, category === opt.id && styles.chipActive]}
                >
                  <Text style={styles.chipText}>{opt.label}</Text>
                </Pressable>
              ))}
            </View>
            <View style={styles.chipRow}>
              {(["low", "medium", "high", "urgent"] as const).map((p) => (
                <Pressable
                  key={p}
                  onPress={() => setPriority(p)}
                  style={[styles.chip, priority === p && styles.chipActive]}
                >
                  <Text style={styles.chipText}>{p}</Text>
                </Pressable>
              ))}
            </View>
            <Input
              label="Due Date (YYYY-MM-DD)"
              onChangeText={setDueDate}
              placeholder="YYYY-MM-DD"
              value={dueDate}
            />
            <Button disabled={submitting} onPress={() => void handleCreate()}>
              {submitting ? "Adding..." : "Add Task"}
            </Button>
          </Card>

          <Card>
            <View style={styles.sectionHeader}>
              <FileSearch color={colors.accent} size={16} />
              <Text style={styles.cardTitle}>Extract from Document</Text>
            </View>
            {docs.length > 0 ? (
              <View style={styles.section}>
                <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                  {docs.map((doc) => (
                    <Pressable
                      key={doc.id}
                      onPress={() => setSelectedDocId(doc.id)}
                      style={[styles.chip, selectedDocId === doc.id && styles.chipActive]}
                    >
                      <Text numberOfLines={1} style={styles.chipText}>
                        {doc.filename}
                      </Text>
                    </Pressable>
                  ))}
                </ScrollView>
                <Button disabled={extracting} onPress={() => void handleExtract()} variant="secondary">
                  {extracting ? "Scanning..." : "Extract Due Dates & Actions"}
                </Button>
              </View>
            ) : (
              <Text style={styles.muted}>
                Upload a PDF or TXT document in Documents first to extract action items.
              </Text>
            )}
          </Card>

          <View style={styles.chipRow}>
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
          </View>

          {loading ? (
            <LoadingIndicator label="Loading tasks" />
          ) : filteredTasks.length === 0 ? (
            <EmptyState
              description="Add a task above or extract due dates from your documents."
              icon={<ListTodo color={colors.primary} size={28} />}
              title="No tasks here"
            />
          ) : (
            <View style={styles.section}>
              {pagedTasks.map((task) => {
                const isDone = task.status === "done";
                return (
                  <Card key={task.id}>
                    <View style={styles.taskRow}>
                      <Pressable onPress={() => void handleToggle(task)}>
                        {isDone ? (
                          <CheckCircle2 color={colors.success} size={22} />
                        ) : (
                          <Circle color={colors.muted} size={22} />
                        )}
                      </Pressable>
                      <View style={{ flex: 1, gap: 4 }}>
                        <Text style={[styles.taskTitle, isDone && styles.taskDone]}>{task.title}</Text>
                        <View style={styles.chipRow}>
                          <Badge variant="neutral">{task.category.replace("_", " ")}</Badge>
                          <Badge
                            variant={
                              task.priority === "urgent" || task.priority === "high"
                                ? "warning"
                                : "neutral"
                            }
                          >
                            {task.priority}
                          </Badge>
                          {task.due_date ? <Badge variant="info">{`Due ${task.due_date}`}</Badge> : null}
                          {task.amount && task.currency ? (
                            <Badge variant="neutral">
                              {`${task.currency} ${task.amount}`}
                            </Badge>
                          ) : null}
                        </View>
                        {task.source_excerpt ? (
                          <Text style={styles.muted}>Source: {task.source_excerpt}</Text>
                        ) : null}
                      </View>
                      <Pressable onPress={() => handleDelete(task)}>
                        <Trash2 color={colors.muted} size={18} />
                      </Pressable>
                    </View>
                  </Card>
                );
              })}
              {totalTaskPages > 1 ? (
                <View style={styles.paginationRow}>
                  <Button
                    disabled={safeTaskPage <= 1}
                    onPress={() => setTaskPage((p) => Math.max(1, p - 1))}
                    size="sm"
                    variant="secondary"
                  >
                    Prev
                  </Button>
                  <Text style={styles.muted}>
                    {`Page ${safeTaskPage} of ${totalTaskPages}`}
                  </Text>
                  <Button
                    disabled={safeTaskPage >= totalTaskPages}
                    onPress={() => setTaskPage((p) => Math.min(totalTaskPages, p + 1))}
                    size="sm"
                    variant="secondary"
                  >
                    Next
                  </Button>
                </View>
              ) : null}
            </View>
          )}
        </ScrollView>
      </PageContainer>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  scrollContent: { gap: spacing.md, paddingBottom: 112 },
  section: { gap: spacing.sm },
  sectionHeader: { flexDirection: "row", alignItems: "center", gap: spacing.xs },
  cardTitle: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.heading3.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
  chipRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs },
  chip: {
    backgroundColor: colors.elevated,
    borderColor: colors.border,
    borderRadius: radius.md,
    borderWidth: 1,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs,
    marginRight: spacing.xs,
  },
  chipActive: { borderColor: colors.primary },
  chipText: {
    color: colors.text,
    fontSize: typography.caption.fontSize,
    textTransform: "capitalize",
  },
  taskRow: { flexDirection: "row", alignItems: "flex-start", gap: spacing.sm },
  taskTitle: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
    fontWeight: "600",
  },
  taskDone: { color: colors.muted, textDecorationLine: "line-through" },
  paginationRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: spacing.sm,
    paddingTop: spacing.xs,
  },
  muted: { color: colors.muted, fontSize: typography.caption.fontSize },
  errorText: { color: colors.error, fontSize: typography.body.fontSize },
  noticeText: { color: colors.success, fontSize: typography.body.fontSize },
});
