import { useCallback, useEffect, useState } from "react";
import { Alert, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import {
  Brain,
  CheckCircle2,
  FileText,
  MessageSquare,
  RefreshCw,
  Trash2,
  XCircle,
} from "lucide-react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { useAuth } from "../../contexts/AuthContext";
import { Badge, Button, Card, EmptyState, Input, LoadingIndicator } from "../../components/ui";
import { PageContainer } from "../../components/layout/PageContainer";
import { PageHeading } from "../../components/layout/PageHeading";

type VerificationStatus = "pending_review" | "confirmed" | "rejected" | "archived" | "conflicted";

interface MemorySource {
  id: string;
  source_type: string;
  page_number: number | null;
  source_excerpt: string;
  source_reference: string;
}

interface MemoryFactSummary {
  id: string;
  subject_entity_id: string;
  subject_name: string;
  subject_type: string;
  predicate: string;
  object_value: string;
  fact_category: string;
  confidence: number;
  source_type: "document" | "conversation" | "manual";
  verification_status: VerificationStatus;
  conflict_group_id: string | null;
  valid_from: string | null;
  valid_until: string | null;
  updated_at: string;
  source_reference: string | null;
  page_number: number | null;
}

interface MemoryFactDetail extends MemoryFactSummary {
  sources: MemorySource[];
  conflicting_facts: MemoryFactSummary[];
}

interface MemoryDashboardSummary {
  total_facts: number;
  confirmed_facts: number;
  pending_review_facts: number;
  conflicted_facts: number;
}

interface MemoryListResponse {
  items: MemoryFactSummary[];
  summary: MemoryDashboardSummary;
}

function getApiBaseUrl() {
  const value = process.env.EXPO_PUBLIC_API_BASE_URL?.trim();
  if (!value) {
    throw new Error("EXPO_PUBLIC_API_BASE_URL is not configured.");
  }
  return value.replace(/\/+$/, "");
}

function statusVariant(status: VerificationStatus) {
  if (status === "confirmed") return "success";
  if (status === "pending_review") return "warning";
  if (status === "conflicted" || status === "rejected") return "error";
  return "neutral";
}

function formatConfidenceEstimate(confidence: number, status: VerificationStatus) {
  const tier = confidence >= 0.85 ? "High" : confidence >= 0.6 ? "Moderate" : "Low";
  const verification = status === "confirmed" ? "user confirmed" : "unverified";
  return `Extraction estimate: ${tier} (${verification})`;
}

export default function MemoryScreen() {
  const { session } = useAuth();
  const [memories, setMemories] = useState<MemoryFactSummary[]>([]);
  const [summary, setSummary] = useState<MemoryDashboardSummary>({
    total_facts: 0,
    confirmed_facts: 0,
    pending_review_facts: 0,
    conflicted_facts: 0,
  });
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<MemoryFactDetail | null>(null);
  const [groupByEntity, setGroupByEntity] = useState(true);
  const [busy, setBusy] = useState(false);

  const fetchJson = useCallback(
    async <T,>(path: string, init?: RequestInit): Promise<T> => {
      const token = session?.access_token;
      if (!token) throw new Error("Sign in to access personal memories.");
      const response = await fetch(`${getApiBaseUrl()}/api/v1/memories${path}`, {
        ...init,
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
          ...(init?.headers ?? {}),
        },
      });
      if (response.status === 204) return undefined as T;
      const body = (await response.json().catch(() => null)) as T | { detail?: string } | null;
      if (!response.ok) {
        throw new Error(
          body && typeof body === "object" && "detail" in body
            ? (body.detail ?? "Memory request failed.")
            : "Memory request failed.",
        );
      }
      return body as T;
    },
    [session?.access_token],
  );

  const [memOffset, setMemOffset] = useState(0);
  const MEM_PAGE_SIZE = 20;

  const loadMemories = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({
        limit: String(MEM_PAGE_SIZE),
        offset: String(memOffset),
      });
      if (statusFilter !== "all") params.set("verification_status", statusFilter);
      if (search.trim()) params.set("search", search.trim());
      const data = await fetchJson<MemoryListResponse>(`?${params.toString()}`);
      setMemories(data.items);
      setSummary(data.summary);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load memories.");
    } finally {
      setLoading(false);
    }
  }, [fetchJson, memOffset, search, statusFilter]);

  useEffect(() => {
    setMemOffset(0);
  }, [search, statusFilter]);

  useEffect(() => {
    void loadMemories();
  }, [loadMemories]);

  const openDetail = async (id: string) => {
    setBusy(true);
    try {
      const detail = await fetchJson<MemoryFactDetail>(`/${id}`);
      setSelected(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load memory detail.");
    } finally {
      setBusy(false);
    }
  };

  const handleAction = async (id: string, action: "confirm" | "reject" | "archive") => {
    setBusy(true);
    try {
      const updated = await fetchJson<MemoryFactDetail>(`/${id}/${action}`, { method: "PATCH" });
      setSelected(updated);
      await loadMemories();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = (id: string) => {
    Alert.alert("Delete memory", "Delete this memory permanently? Original sources are preserved.", [
      { text: "Cancel", style: "cancel" },
      {
        text: "Delete",
        style: "destructive",
        onPress: () => {
          void (async () => {
            setBusy(true);
            try {
              await fetchJson<void>(`/${id}`, { method: "DELETE" });
              setSelected(null);
              await loadMemories();
            } catch (err) {
              setError(err instanceof Error ? err.message : "Delete failed.");
            } finally {
              setBusy(false);
            }
          })();
        },
      },
    ]);
  };

  return (
    <PageContainer scrollable={false}>
      <ScrollView
        contentContainerStyle={styles.scrollContent}
        keyboardDismissMode="on-drag"
        keyboardShouldPersistTaps="handled"
      >
        <PageHeading
          description="Review, confirm, and manage structured personal facts extracted from your documents and conversations."
          title="Personal Memory"
        />

        <View style={styles.metricsRow}>
          <Card style={styles.metricCard}>
            <Text style={styles.metricLabel}>Total</Text>
            <Text style={styles.metricValue}>{summary.total_facts}</Text>
          </Card>
          <Card style={styles.metricCard}>
            <Text style={styles.metricLabel}>Confirmed</Text>
            <Text style={[styles.metricValue, { color: colors.success }]}>
              {summary.confirmed_facts}
            </Text>
          </Card>
          <Card style={styles.metricCard}>
            <Text style={styles.metricLabel}>Pending</Text>
            <Text style={[styles.metricValue, { color: colors.warning }]}>
              {summary.pending_review_facts}
            </Text>
          </Card>
          <Card style={styles.metricCard}>
            <Text style={styles.metricLabel}>Conflicted</Text>
            <Text style={[styles.metricValue, { color: colors.error }]}>
              {summary.conflicted_facts}
            </Text>
          </Card>
        </View>

        <View style={styles.searchRow}>
          <View style={styles.searchInput}>
            <Input
              label="Search memories"
              onChangeText={setSearch}
              placeholder="Search facts or entities..."
              type="search"
              value={search}
            />
          </View>
          <Button
            onPress={() => setGroupByEntity((prev) => !prev)}
            size="sm"
            variant="outline"
          >
            {groupByEntity ? "Grouped" : "Flat"}
          </Button>
          <Button
            leadingIcon={<RefreshCw color={colors.text} size={16} />}
            onPress={() => void loadMemories()}
            size="sm"
            variant="secondary"
          >
            Refresh
          </Button>
        </View>

        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.filterRow}>
          {(["all", "pending_review", "confirmed", "conflicted", "archived"] as const).map(
            (status) => (
              <Pressable
                key={status}
                onPress={() => setStatusFilter(status)}
                style={[styles.filterChip, statusFilter === status && styles.filterChipActive]}
              >
                <Text style={styles.filterText}>{status.replace("_", " ")}</Text>
              </Pressable>
            ),
          )}
        </ScrollView>

        {error && <Text style={styles.errorText}>{error}</Text>}

        {selected && (
          <Card>
            <View style={styles.detailHeader}>
              <Badge variant={statusVariant(selected.verification_status)}>
                {selected.verification_status.replace("_", " ")}
              </Badge>
              <Button onPress={() => setSelected(null)} size="sm" variant="ghost">
                Close
              </Button>
            </View>
            <Text style={styles.factTitle}>
              {selected.subject_name} {selected.predicate} {selected.object_value}
            </Text>
            <Text style={styles.metaText}>
              Category: {selected.fact_category} ·{" "}
              {formatConfidenceEstimate(selected.confidence, selected.verification_status)}
            </Text>
            <View style={styles.actionsRow}>
              {selected.verification_status !== "confirmed" && (
                <Button
                  disabled={busy}
                  leadingIcon={<CheckCircle2 color={colors.background} size={14} />}
                  onPress={() => void handleAction(selected.id, "confirm")}
                  size="sm"
                >
                  Confirm
                </Button>
              )}
              {selected.verification_status !== "rejected" && (
                <Button
                  disabled={busy}
                  leadingIcon={<XCircle color={colors.text} size={14} />}
                  onPress={() => void handleAction(selected.id, "reject")}
                  size="sm"
                  variant="secondary"
                >
                  Reject
                </Button>
              )}
              <Button
                disabled={busy}
                leadingIcon={<Trash2 color={colors.secondary} size={14} />}
                onPress={() => handleDelete(selected.id)}
                size="sm"
                variant="outline"
              >
                Delete
              </Button>
            </View>
            {selected.sources.map((src) => (
              <View key={src.id} style={styles.sourceBox}>
                <Text style={styles.sourceRef}>
                  {src.source_reference}
                  {src.page_number ? ` · p.${src.page_number}` : ""}
                </Text>
                <Text style={styles.sourceExcerpt}>“{src.source_excerpt}”</Text>
              </View>
            ))}
          </Card>
        )}

        {loading ? (
          <LoadingIndicator label="Loading personal memory..." />
        ) : memories.length === 0 ? (
          <EmptyState
            description="Upload documents or extract facts from conversations to populate your personal memory."
            icon={<Brain color={colors.primary} size={28} />}
            title="No memories found"
          />
        ) : groupByEntity ? (
          <View style={styles.list}>
            {Object.values(
              memories.reduce<
                Record<string, { entityId: string; name: string; type: string; items: MemoryFactSummary[] }>
              >((acc, fact) => {
                const key = fact.subject_entity_id;
                if (!acc[key]) {
                  acc[key] = {
                    entityId: key,
                    name: fact.subject_name,
                    type: fact.subject_type,
                    items: [],
                  };
                }
                acc[key].items.push(fact);
                return acc;
              }, {}),
            ).map((group) => (
              <Card key={group.entityId}>
                <View style={styles.cardHeader}>
                  <Text style={styles.factTitle}>{group.name}</Text>
                  <Badge variant="neutral">{group.type}</Badge>
                </View>
                <View style={{ gap: spacing.xs, marginTop: spacing.xs }}>
                  {group.items.map((item) => (
                    <Pressable
                      key={item.id}
                      onPress={() => void openDetail(item.id)}
                      style={styles.sourceBox}
                    >
                      <View style={styles.cardHeader}>
                        <Text style={styles.factTitle}>
                          {item.predicate} {item.object_value}
                        </Text>
                        <Badge variant={statusVariant(item.verification_status)}>
                          {item.verification_status.replace("_", " ")}
                        </Badge>
                      </View>
                      <Text style={styles.metaText}>
                        {item.source_reference || item.source_type} · {item.fact_category}
                      </Text>
                    </Pressable>
                  ))}
                </View>
              </Card>
            ))}
          </View>
        ) : (
          <View style={styles.list}>
            {memories.map((item) => (
              <Card key={item.id} onPress={() => void openDetail(item.id)} variant="interactive">
                <View style={styles.cardHeader}>
                  <Text style={styles.factTitle}>
                    {item.subject_name} {item.predicate} {item.object_value}
                  </Text>
                  <Badge variant={statusVariant(item.verification_status)}>
                    {item.verification_status.replace("_", " ")}
                  </Badge>
                </View>
                <View style={styles.metaRow}>
                  {item.source_type === "document" ? (
                    <FileText color={colors.muted} size={12} />
                  ) : (
                    <MessageSquare color={colors.muted} size={12} />
                  )}
                  <Text style={styles.metaText}>
                    {item.source_reference || item.source_type} · {item.fact_category}
                  </Text>
                </View>
              </Card>
            ))}
          </View>
        )}
        {(memOffset > 0 || memories.length >= MEM_PAGE_SIZE) ? (
          <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: spacing.sm }}>
            <Button
              disabled={memOffset <= 0 || loading}
              onPress={() => setMemOffset((prev) => Math.max(0, prev - MEM_PAGE_SIZE))}
              size="sm"
              variant="secondary"
            >
              Prev
            </Button>
            <Text style={styles.metricLabel}>
              {`Page ${Math.floor(memOffset / MEM_PAGE_SIZE) + 1}`}
            </Text>
            <Button
              disabled={memories.length < MEM_PAGE_SIZE || loading}
              onPress={() => setMemOffset((prev) => prev + MEM_PAGE_SIZE)}
              size="sm"
              variant="secondary"
            >
              Next
            </Button>
          </View>
        ) : null}
      </ScrollView>
    </PageContainer>
  );
}

const styles = StyleSheet.create({
  scrollContent: {
    gap: spacing.md,
    paddingBottom: 112,
  },
  metricsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: spacing.sm,
  },
  metricCard: {
    flexGrow: 1,
    minWidth: 140,
  },
  metricLabel: {
    color: colors.muted,
    fontSize: typography.caption.fontSize,
  },
  metricValue: {
    color: colors.text,
    fontSize: typography.heading2.fontSize,
    fontWeight: "700",
    marginTop: spacing.xs,
  },
  searchRow: {
    flexDirection: "row",
    alignItems: "flex-end",
    gap: spacing.sm,
  },
  searchInput: {
    flex: 1,
  },
  filterRow: {
    flexDirection: "row",
  },
  filterChip: {
    backgroundColor: colors.elevated,
    borderColor: colors.border,
    borderRadius: radius.md,
    borderWidth: 1,
    marginRight: spacing.xs,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs,
  },
  filterChipActive: {
    borderColor: colors.primary,
  },
  filterText: {
    color: colors.text,
    fontSize: typography.caption.fontSize,
    textTransform: "capitalize",
  },
  list: {
    gap: spacing.sm,
  },
  cardHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    gap: spacing.sm,
  },
  factTitle: {
    color: colors.text,
    flex: 1,
    fontSize: typography.body.fontSize,
    fontWeight: "600",
  },
  metaRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.xs,
    marginTop: spacing.xs,
  },
  metaText: {
    color: colors.muted,
    fontSize: typography.caption.fontSize,
  },
  detailHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: spacing.xs,
  },
  actionsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: spacing.xs,
    marginTop: spacing.sm,
  },
  sourceBox: {
    backgroundColor: colors.elevated,
    borderRadius: radius.md,
    marginTop: spacing.sm,
    padding: spacing.sm,
  },
  sourceRef: {
    color: colors.secondary,
    fontSize: typography.caption.fontSize,
    fontWeight: "600",
  },
  sourceExcerpt: {
    color: colors.muted,
    fontSize: typography.caption.fontSize,
    marginTop: 4,
  },
  errorText: {
    color: colors.error,
    fontSize: typography.body.fontSize,
  },
});
