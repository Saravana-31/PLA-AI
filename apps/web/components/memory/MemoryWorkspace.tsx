"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Archive,
  Brain,
  CheckCircle2,
  Edit3,
  FileText,
  MessageSquare,
  RefreshCw,
  Search,
  Trash2,
  XCircle,
} from "lucide-react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, Card, EmptyState, Input, LoadingIndicator } from "../ui";

type VerificationStatus =
  | "pending_review"
  | "confirmed"
  | "rejected"
  | "archived"
  | "conflicted";
type SourceType = "document" | "conversation" | "manual";

interface MemorySource {
  id: string;
  source_type: SourceType;
  document_id: string | null;
  conversation_id: string | null;
  page_number: number | null;
  source_excerpt: string;
  source_reference: string;
  source_date: string | null;
  created_at: string;
}

interface EntityAlias {
  value: string;
  normalized: string;
  source?: string | null;
}

interface KnowledgeEntity {
  id: string;
  canonical_name: string;
  entity_type: string;
  description: string | null;
  aliases: EntityAlias[];
  created_at: string;
  updated_at: string;
}

interface EntityRelationship {
  id: string;
  source_entity_id: string;
  source_entity_name: string | null;
  target_entity_id: string;
  target_entity_name: string | null;
  relationship_type: string;
  confidence: number;
  source_reference: string | null;
}

interface MemoryFactSummary {
  id: string;
  subject_entity_id: string;
  subject_name: string;
  subject_type: string;
  predicate: string;
  object_value: string;
  object_entity_id: string | null;
  object_entity_name: string | null;
  fact_category: string;
  confidence: number;
  source_type: SourceType;
  verification_status: VerificationStatus;
  conflict_group_id: string | null;
  valid_from: string | null;
  valid_until: string | null;
  source_date: string | null;
  extracted_at: string;
  updated_at: string;
  source_reference: string | null;
  page_number: number | null;
}

interface MemoryFactDetail extends MemoryFactSummary {
  sources: MemorySource[];
  relationships: EntityRelationship[];
  conflicting_facts: MemoryFactSummary[];
}

interface KnowledgeEntityDetail extends KnowledgeEntity {
  facts: MemoryFactSummary[];
  relationships: EntityRelationship[];
  sources: MemorySource[];
}

interface MemoryDashboardSummary {
  total_facts: number;
  confirmed_facts: number;
  pending_review_facts: number;
  conflicted_facts: number;
  archived_facts: number;
  rejected_facts: number;
}

interface MemoryListResponse {
  items: MemoryFactSummary[];
  total: number;
  summary: MemoryDashboardSummary;
}

interface EntityListResponse {
  items: KnowledgeEntity[];
  total: number;
}

function statusBadgeVariant(status: VerificationStatus) {
  if (status === "confirmed") return "success";
  if (status === "pending_review") return "warning";
  if (status === "conflicted" || status === "rejected") return "error";
  return "neutral";
}

function statusLabel(status: VerificationStatus) {
  switch (status) {
    case "pending_review":
      return "Pending review";
    case "confirmed":
      return "Confirmed";
    case "conflicted":
      return "Conflicted";
    case "archived":
      return "Archived";
    case "rejected":
      return "Rejected";
  }
}

function formatConfidenceEstimate(confidence: number, status: VerificationStatus) {
  const tier = confidence >= 0.85 ? "High" : confidence >= 0.6 ? "Moderate" : "Low";
  const verification = status === "confirmed" ? "user confirmed" : "unverified";
  return `Extraction estimate: ${tier} (${verification})`;
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { cache: "no-store", ...init });
  if (response.status === 204) {
    return undefined as T;
  }
  const payload = (await response.json().catch(() => null)) as T | { detail?: string } | null;
  if (!response.ok) {
    throw new Error(
      payload && typeof payload === "object" && "detail" in payload
        ? (payload.detail ?? "Memory request failed.")
        : "Memory request failed.",
    );
  }
  return payload as T;
}

export function MemoryWorkspace() {
  const [viewMode, setViewMode] = useState<"memories" | "entities">("memories");
  const [groupByEntity, setGroupByEntity] = useState(true);
  const [memories, setMemories] = useState<MemoryFactSummary[]>([]);
  const [entities, setEntities] = useState<KnowledgeEntity[]>([]);
  const [summary, setSummary] = useState<MemoryDashboardSummary>({
    total_facts: 0,
    confirmed_facts: 0,
    pending_review_facts: 0,
    conflicted_facts: 0,
    archived_facts: 0,
    rejected_facts: 0,
  });
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [sourceFilter, setSourceFilter] = useState<string>("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedFact, setSelectedFact] = useState<MemoryFactDetail | null>(null);
  const [selectedEntity, setSelectedEntity] = useState<KnowledgeEntityDetail | null>(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editPredicate, setEditPredicate] = useState("");
  const [editObject, setEditObject] = useState("");
  const [editCategory, setEditCategory] = useState("");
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
      if (sourceFilter !== "all") params.set("source_type", sourceFilter);
      if (search.trim()) params.set("search", search.trim());
      const data = await requestJson<MemoryListResponse>(`/api/memories?${params.toString()}`);
      setMemories(data.items);
      setSummary(data.summary);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load memories.");
    } finally {
      setLoading(false);
    }
  }, [memOffset, search, sourceFilter, statusFilter]);

  useEffect(() => {
    setMemOffset(0);
  }, [search, sourceFilter, statusFilter]);

  const loadEntities = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ limit: "50" });
      if (search.trim()) params.set("search", search.trim());
      const data = await requestJson<EntityListResponse>(
        `/api/memories/entities?${params.toString()}`,
      );
      setEntities(data.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load entities.");
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    if (viewMode === "memories") {
      void loadMemories();
    } else {
      void loadEntities();
    }
  }, [viewMode, loadMemories, loadEntities]);

  const openFactDetail = async (factId: string) => {
    setActionBusy(true);
    setEditing(false);
    setSelectedEntity(null);
    try {
      const detail = await requestJson<MemoryFactDetail>(`/api/memories/${factId}`);
      setSelectedFact(detail);
      setEditPredicate(detail.predicate);
      setEditObject(detail.object_value);
      setEditCategory(detail.fact_category);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load memory detail.");
    } finally {
      setActionBusy(false);
    }
  };

  const openEntityDetail = async (entityId: string) => {
    setActionBusy(true);
    setSelectedFact(null);
    try {
      const detail = await requestJson<KnowledgeEntityDetail>(
        `/api/memories/entities/${entityId}`,
      );
      setSelectedEntity(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load entity detail.");
    } finally {
      setActionBusy(false);
    }
  };

  const runLifecycleAction = async (
    factId: string,
    action: "confirm" | "reject" | "archive" | "delete",
  ) => {
    if (
      action === "delete" &&
      !window.confirm(
        "Delete this memory permanently? Original documents and conversations will not be deleted.",
      )
    ) {
      return;
    }
    setActionBusy(true);
    setError(null);
    try {
      if (action === "delete") {
        await requestJson<void>(`/api/memories/${factId}`, { method: "DELETE" });
        setSelectedFact(null);
      } else {
        const updated = await requestJson<MemoryFactDetail>(`/api/memories/${factId}/${action}`, {
          method: "PATCH",
        });
        setSelectedFact(updated);
      }
      await loadMemories();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setActionBusy(false);
    }
  };

  const saveEdit = async () => {
    if (!selectedFact) return;
    setActionBusy(true);
    setError(null);
    try {
      const updated = await requestJson<MemoryFactDetail>(`/api/memories/${selectedFact.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          predicate: editPredicate.trim(),
          object_value: editObject.trim(),
          fact_category: editCategory.trim(),
        }),
      });
      setSelectedFact(updated);
      setEditing(false);
      await loadMemories();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save edits.");
    } finally {
      setActionBusy(false);
    }
  };

  const resolveConflict = async (conflictGroupId: string, winningFactId: string) => {
    setActionBusy(true);
    setError(null);
    try {
      const resolved = await requestJson<MemoryFactDetail>(
        `/api/memories/conflicts/${conflictGroupId}/resolve`,
        {
          method: "POST",
          body: JSON.stringify({ winning_fact_id: winningFactId, other_action: "archive" }),
        },
      );
      setSelectedFact(resolved);
      await loadMemories();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resolve conflict.");
    } finally {
      setActionBusy(false);
    }
  };

  return (
    <div style={{ display: "grid", gap: spacing.lg }}>
      {/* Dashboard metrics */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
          gap: spacing.md,
        }}
      >
        {[
          { label: "Total stored facts", value: summary.total_facts, color: colors.text },
          { label: "Confirmed", value: summary.confirmed_facts, color: colors.success },
          { label: "Pending review", value: summary.pending_review_facts, color: colors.warning },
          { label: "Conflicted", value: summary.conflicted_facts, color: colors.error },
        ].map((metric) => (
          <Card key={metric.label}>
            <div style={{ fontSize: typography.caption.fontSize, color: colors.muted }}>
              {metric.label}
            </div>
            <div
              style={{
                marginTop: spacing.xs,
                fontSize: "1.5rem",
                fontWeight: 700,
                color: metric.color,
              }}
            >
              {metric.value}
            </div>
          </Card>
        ))}
      </div>

      {/* Controls */}
      <Card>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: spacing.sm,
            alignItems: "flex-end",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", gap: spacing.xs }}>
            <Button
              onPress={() => setViewMode("memories")}
              size="sm"
              variant={viewMode === "memories" ? "primary" : "secondary"}
            >
              Memories
            </Button>
            <Button
              onPress={() => setViewMode("entities")}
              size="sm"
              variant={viewMode === "entities" ? "primary" : "secondary"}
            >
              Entities
            </Button>
            {viewMode === "memories" && (
              <Button
                onPress={() => setGroupByEntity((prev) => !prev)}
                size="sm"
                variant={groupByEntity ? "outline" : "ghost"}
              >
                {groupByEntity ? "Grouped by entity" : "Flat list"}
              </Button>
            )}
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: spacing.sm, alignItems: "flex-end" }}>
            <div style={{ minWidth: 220 }}>
              <Input
                label="Search"
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search facts or entities..."
                type="search"
                value={search}
              />
            </div>
            {viewMode === "memories" && (
              <>
                <select
                  aria-label="Filter by verification status"
                  onChange={(e) => setStatusFilter(e.target.value)}
                  style={{
                    backgroundColor: colors.elevated,
                    color: colors.text,
                    border: `1px solid ${colors.border}`,
                    borderRadius: radius.md,
                    padding: "10px 12px",
                    fontSize: typography.body.fontSize,
                    minHeight: 44,
                  }}
                  value={statusFilter}
                >
                  <option value="all">All statuses</option>
                  <option value="pending_review">Pending review</option>
                  <option value="confirmed">Confirmed</option>
                  <option value="conflicted">Conflicted</option>
                  <option value="archived">Archived</option>
                  <option value="rejected">Rejected</option>
                </select>
                <select
                  aria-label="Filter by source type"
                  onChange={(e) => setSourceFilter(e.target.value)}
                  style={{
                    backgroundColor: colors.elevated,
                    color: colors.text,
                    border: `1px solid ${colors.border}`,
                    borderRadius: radius.md,
                    padding: "10px 12px",
                    fontSize: typography.body.fontSize,
                    minHeight: 44,
                  }}
                  value={sourceFilter}
                >
                  <option value="all">All sources</option>
                  <option value="document">Documents</option>
                  <option value="conversation">Conversations</option>
                  <option value="manual">Manual</option>
                </select>
              </>
            )}
            <Button
              aria-label="Refresh memories"
              leadingIcon={<RefreshCw size={14} />}
              onPress={() => (viewMode === "memories" ? void loadMemories() : void loadEntities())}
              size="sm"
              variant="secondary"
            >
              Refresh
            </Button>
          </div>
        </div>
      </Card>

      {error && (
        <Card>
          <div style={{ color: colors.error, fontSize: typography.body.fontSize }}>{error}</div>
        </Card>
      )}

      {/* Main split layout */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns:
            selectedFact || selectedEntity ? "minmax(0, 1.3fr) minmax(0, 1fr)" : "minmax(0, 1fr)",
          gap: spacing.lg,
          alignItems: "start",
        }}
      >
        {/* List column */}
        <div>
          {loading ? (
            <Card>
              <LoadingIndicator label="Loading personal knowledge..." />
            </Card>
          ) : viewMode === "memories" ? (
            memories.length === 0 ? (
              <EmptyState
                description="Upload documents or extract facts from conversations to populate your personal memory."
                icon={<Brain aria-hidden="true" color={colors.primary} size={28} />}
                title="No memories match your filters"
              />
            ) : groupByEntity ? (
              <div style={{ display: "grid", gap: spacing.md }}>
                {Object.values(
                  memories.reduce<
                    Record<
                      string,
                      { entityId: string; name: string; type: string; items: MemoryFactSummary[] }
                    >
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
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        marginBottom: spacing.sm,
                      }}
                    >
                      <button
                        onClick={() => void openEntityDetail(group.entityId)}
                        style={{
                          background: "none",
                          border: "none",
                          color: colors.primary,
                          cursor: "pointer",
                          padding: 0,
                          fontSize: typography.heading3.fontSize,
                          fontWeight: 600,
                        }}
                        type="button"
                      >
                        {group.name}
                      </button>
                      <Badge variant="neutral">{group.type}</Badge>
                    </div>
                    <div style={{ display: "grid", gap: spacing.xs }}>
                      {group.items.map((fact) => (
                        <button
                          key={fact.id}
                          onClick={() => void openFactDetail(fact.id)}
                          style={{
                            textAlign: "left",
                            backgroundColor: colors.elevated,
                            border: `1px solid ${
                              selectedFact?.id === fact.id ? colors.primary : colors.border
                            }`,
                            borderRadius: radius.md,
                            padding: spacing.sm,
                            cursor: "pointer",
                            color: colors.text,
                          }}
                          type="button"
                        >
                          <div
                            style={{
                              display: "flex",
                              justifyContent: "space-between",
                              alignItems: "center",
                              gap: spacing.sm,
                            }}
                          >
                            <span style={{ fontWeight: 500 }}>
                              <span style={{ color: colors.muted }}>{fact.predicate}</span>{" "}
                              {fact.object_value}
                            </span>
                            <Badge variant={statusBadgeVariant(fact.verification_status)}>
                              {statusLabel(fact.verification_status)}
                            </Badge>
                          </div>
                          <div
                            style={{
                              marginTop: 4,
                              fontSize: typography.caption.fontSize,
                              color: colors.muted,
                            }}
                          >
                            {fact.source_reference || fact.source_type} · {fact.fact_category}
                          </div>
                        </button>
                      ))}
                    </div>
                  </Card>
                ))}
              </div>
            ) : (
              <div style={{ display: "grid", gap: spacing.sm }}>
                {memories.map((fact) => (
                  <Card
                    key={fact.id}
                    onPress={() => void openFactDetail(fact.id)}
                    style={{
                      borderColor: selectedFact?.id === fact.id ? colors.primary : colors.border,
                    }}
                    variant="interactive"
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        gap: spacing.sm,
                        alignItems: "center",
                      }}
                    >
                      <div style={{ fontWeight: 600, color: colors.text }}>
                        {fact.subject_name}{" "}
                        <span style={{ color: colors.muted, fontWeight: 400 }}>
                          {fact.predicate}
                        </span>{" "}
                        {fact.object_value}
                      </div>
                      <Badge variant={statusBadgeVariant(fact.verification_status)}>
                        {statusLabel(fact.verification_status)}
                      </Badge>
                    </div>
                    <div
                      style={{
                        display: "flex",
                        flexWrap: "wrap",
                        gap: spacing.sm,
                        marginTop: spacing.xs,
                        fontSize: typography.caption.fontSize,
                        color: colors.muted,
                        alignItems: "center",
                      }}
                    >
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                        {fact.source_type === "document" ? (
                          <FileText size={12} />
                        ) : (
                          <MessageSquare size={12} />
                        )}
                        {fact.source_reference || fact.source_type}
                      </span>
                      <span>· {fact.fact_category}</span>
                      <span>· Updated {new Date(fact.updated_at).toLocaleDateString()}</span>
                    </div>
                  </Card>
                ))}
              </div>
            )
          ) : entities.length === 0 ? (
            <EmptyState
              description="Extracted people, skills, projects, and organizations will appear here."
              icon={<Search aria-hidden="true" color={colors.primary} size={28} />}
              title="No entities found"
            />
          ) : (
            <div style={{ display: "grid", gap: spacing.sm }}>
              {entities.map((entity) => (
                <Card
                  key={entity.id}
                  onPress={() => void openEntityDetail(entity.id)}
                  variant="interactive"
                >
                  <div style={{ display: "flex", justifyContent: "space-between", gap: spacing.sm }}>
                    <span style={{ fontWeight: 600, color: colors.text }}>
                      {entity.canonical_name}
                    </span>
                    <Badge variant="neutral">{entity.entity_type}</Badge>
                  </div>
                  {entity.aliases.length > 0 && (
                    <div
                      style={{
                        marginTop: spacing.xs,
                        fontSize: typography.caption.fontSize,
                        color: colors.muted,
                      }}
                    >
                      Aliases: {entity.aliases.map((a) => a.value).join(", ")}
                    </div>
                  )}
                </Card>
              ))}
            </div>
          )}
          {viewMode === "memories" && (memOffset > 0 || memories.length >= MEM_PAGE_SIZE) ? (
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                marginTop: spacing.md,
              }}
            >
              <Button
                disabled={memOffset <= 0 || loading}
                onPress={() => setMemOffset((prev) => Math.max(0, prev - MEM_PAGE_SIZE))}
                size="sm"
                variant="secondary"
              >
                Previous
              </Button>
              <span style={{ color: colors.muted, fontSize: typography.caption.fontSize }}>
                {`Page ${Math.floor(memOffset / MEM_PAGE_SIZE) + 1}`}
              </span>
              <Button
                disabled={memories.length < MEM_PAGE_SIZE || loading}
                onPress={() => setMemOffset((prev) => prev + MEM_PAGE_SIZE)}
                size="sm"
                variant="secondary"
              >
                Next
              </Button>
            </div>
          ) : null}
        </div>

        {/* Detail panel */}
        {selectedFact && (
          <Card>
            <div style={{ display: "grid", gap: spacing.md }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <Badge variant={statusBadgeVariant(selectedFact.verification_status)}>
                  {statusLabel(selectedFact.verification_status)}
                </Badge>
                <Button onPress={() => setSelectedFact(null)} size="sm" variant="ghost">
                  Close
                </Button>
              </div>

              {editing ? (
                <div style={{ display: "grid", gap: spacing.sm }}>
                  <Input
                    label="Predicate"
                    onChange={(e) => setEditPredicate(e.target.value)}
                    value={editPredicate}
                  />
                  <Input
                    label="Object value"
                    onChange={(e) => setEditObject(e.target.value)}
                    value={editObject}
                  />
                  <Input
                    label="Category"
                    onChange={(e) => setEditCategory(e.target.value)}
                    value={editCategory}
                  />
                  <div style={{ display: "flex", gap: spacing.xs }}>
                    <Button disabled={actionBusy} onPress={() => void saveEdit()} size="sm">
                      Save changes
                    </Button>
                    <Button onPress={() => setEditing(false)} size="sm" variant="secondary">
                      Cancel
                    </Button>
                  </div>
                </div>
              ) : (
                <div>
                  <div style={{ fontSize: typography.heading3.fontSize, fontWeight: 600 }}>
                    <button
                      onClick={() => void openEntityDetail(selectedFact.subject_entity_id)}
                      style={{
                        background: "none",
                        border: "none",
                        color: colors.primary,
                        cursor: "pointer",
                        padding: 0,
                        font: "inherit",
                      }}
                      type="button"
                    >
                      {selectedFact.subject_name}
                    </button>{" "}
                    <span style={{ color: colors.muted }}>{selectedFact.predicate}</span>{" "}
                    {selectedFact.object_entity_id ? (
                      <button
                        onClick={() =>
                          selectedFact.object_entity_id &&
                          void openEntityDetail(selectedFact.object_entity_id)
                        }
                        style={{
                          background: "none",
                          border: "none",
                          color: colors.primary,
                          cursor: "pointer",
                          padding: 0,
                          font: "inherit",
                        }}
                        type="button"
                      >
                        {selectedFact.object_value}
                      </button>
                    ) : (
                      selectedFact.object_value
                    )}
                  </div>
                  <div
                    style={{
                      marginTop: spacing.xs,
                      fontSize: typography.caption.fontSize,
                      color: colors.muted,
                    }}
                  >
                    Category: {selectedFact.fact_category} ·{" "}
                    {formatConfidenceEstimate(
                      selectedFact.confidence,
                      selectedFact.verification_status,
                    )}
                  </div>
                  {(selectedFact.valid_from || selectedFact.valid_until) && (
                    <div
                      style={{
                        marginTop: spacing.xs,
                        fontSize: typography.caption.fontSize,
                        color: colors.muted,
                      }}
                    >
                      Validity:{" "}
                      {selectedFact.valid_from
                        ? new Date(selectedFact.valid_from).toLocaleDateString()
                        : "—"}{" "}
                      to{" "}
                      {selectedFact.valid_until
                        ? new Date(selectedFact.valid_until).toLocaleDateString()
                        : "Present"}
                    </div>
                  )}
                </div>
              )}

              {/* Actions */}
              <div style={{ display: "flex", flexWrap: "wrap", gap: spacing.xs }}>
                {selectedFact.verification_status !== "confirmed" && (
                  <Button
                    disabled={actionBusy}
                    leadingIcon={<CheckCircle2 size={14} />}
                    onPress={() => void runLifecycleAction(selectedFact.id, "confirm")}
                    size="sm"
                  >
                    Confirm
                  </Button>
                )}
                <Button
                  disabled={actionBusy}
                  leadingIcon={<Edit3 size={14} />}
                  onPress={() => setEditing(true)}
                  size="sm"
                  variant="secondary"
                >
                  Edit
                </Button>
                {selectedFact.verification_status !== "rejected" && (
                  <Button
                    disabled={actionBusy}
                    leadingIcon={<XCircle size={14} />}
                    onPress={() => void runLifecycleAction(selectedFact.id, "reject")}
                    size="sm"
                    variant="secondary"
                  >
                    Reject
                  </Button>
                )}
                {selectedFact.verification_status !== "archived" && (
                  <Button
                    disabled={actionBusy}
                    leadingIcon={<Archive size={14} />}
                    onPress={() => void runLifecycleAction(selectedFact.id, "archive")}
                    size="sm"
                    variant="secondary"
                  >
                    Archive
                  </Button>
                )}
                <Button
                  disabled={actionBusy}
                  leadingIcon={<Trash2 size={14} />}
                  onPress={() => void runLifecycleAction(selectedFact.id, "delete")}
                  size="sm"
                  variant="outline"
                >
                  Delete
                </Button>
              </div>

              {/* Conflict resolution */}
              {selectedFact.conflicting_facts.length > 0 && selectedFact.conflict_group_id && (
                <div
                  style={{
                    border: `1px solid ${colors.error}`,
                    borderRadius: radius.md,
                    padding: spacing.sm,
                    display: "grid",
                    gap: spacing.xs,
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: spacing.xs,
                      color: colors.error,
                      fontWeight: 600,
                      fontSize: typography.body.fontSize,
                    }}
                  >
                    <AlertTriangle size={14} /> Conflicting claims detected
                  </div>
                  <Button
                    disabled={actionBusy}
                    onPress={() =>
                      selectedFact.conflict_group_id &&
                      void resolveConflict(selectedFact.conflict_group_id, selectedFact.id)
                    }
                    size="sm"
                  >
                    Keep this claim as confirmed
                  </Button>
                  {selectedFact.conflicting_facts.map((alt) => (
                    <div
                      key={alt.id}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: spacing.xs,
                        fontSize: typography.caption.fontSize,
                      }}
                    >
                      <span>
                        {alt.subject_name} {alt.predicate} {alt.object_value}
                      </span>
                      <Button
                        disabled={actionBusy}
                        onPress={() =>
                          selectedFact.conflict_group_id &&
                          void resolveConflict(selectedFact.conflict_group_id, alt.id)
                        }
                        size="sm"
                        variant="secondary"
                      >
                        Use instead
                      </Button>
                    </div>
                  ))}
                </div>
              )}

              {/* Provenance */}
              <div style={{ display: "grid", gap: spacing.xs }}>
                <div style={{ fontWeight: 600, fontSize: typography.body.fontSize }}>
                  Source evidence ({selectedFact.sources.length})
                </div>
                {selectedFact.sources.map((src) => (
                  <div
                    key={src.id}
                    style={{
                      backgroundColor: colors.elevated,
                      borderRadius: radius.md,
                      padding: spacing.sm,
                      fontSize: typography.caption.fontSize,
                    }}
                  >
                    <div style={{ color: colors.secondary, fontWeight: 600 }}>
                      {src.source_reference}
                      {src.page_number ? ` · Page ${src.page_number}` : ""}
                    </div>
                    <div style={{ color: colors.muted, marginTop: 4 }}>“{src.source_excerpt}”</div>
                  </div>
                ))}
              </div>
            </div>
          </Card>
        )}

        {selectedEntity && (
          <Card>
            <div style={{ display: "grid", gap: spacing.md }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <div style={{ fontSize: typography.heading3.fontSize, fontWeight: 600 }}>
                    {selectedEntity.canonical_name}
                  </div>
                  <Badge variant="neutral">{selectedEntity.entity_type}</Badge>
                </div>
                <Button onPress={() => setSelectedEntity(null)} size="sm" variant="ghost">
                  Close
                </Button>
              </div>
              {selectedEntity.aliases.length > 0 && (
                <div style={{ fontSize: typography.caption.fontSize, color: colors.muted }}>
                  Aliases: {selectedEntity.aliases.map((a) => a.value).join(", ")}
                </div>
              )}
              <div>
                <div style={{ fontWeight: 600, fontSize: typography.body.fontSize }}>
                  Related facts ({selectedEntity.facts.length})
                </div>
                <div style={{ display: "grid", gap: spacing.xs, marginTop: spacing.xs }}>
                  {selectedEntity.facts.map((f) => (
                    <button
                      key={f.id}
                      onClick={() => void openFactDetail(f.id)}
                      style={{
                        textAlign: "left",
                        backgroundColor: colors.elevated,
                        border: `1px solid ${colors.border}`,
                        borderRadius: radius.md,
                        padding: spacing.xs,
                        color: colors.text,
                        cursor: "pointer",
                        fontSize: typography.caption.fontSize,
                      }}
                      type="button"
                    >
                      {f.subject_name} {f.predicate} {f.object_value} (
                      {statusLabel(f.verification_status)})
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}
