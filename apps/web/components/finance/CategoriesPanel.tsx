"use client";

import { useState } from "react";
import { Edit3, Lock, Plus, Tag, Trash2 } from "lucide-react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, Card, EmptyState, Input, LoadingIndicator } from "../ui";
import {
  financeRequestJson,
  type CategoryRecord,
  type TransactionType,
} from "../../lib/finance/types";

interface CategoriesPanelProps {
  categories: CategoryRecord[];
  loading: boolean;
  onChanged: () => void;
}

export function CategoriesPanel({ categories, loading, onChanged }: CategoriesPanelProps) {
  const [name, setName] = useState("");
  const [kind, setKind] = useState<TransactionType>("expense");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const systemCategories = categories.filter((c) => c.is_system);
  const userCategories = categories.filter((c) => !c.is_system);

  const handleCreate = async () => {
    const trimmed = name.trim();
    if (!trimmed) {
      setError("Category name is required.");
      return;
    }
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await financeRequestJson<CategoryRecord>("/api/finance/categories", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: trimmed, kind }),
      });
      setName("");
      setSuccess(`Created category "${trimmed}".`);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create category.");
    } finally {
      setBusy(false);
    }
  };

  const handleRename = async (categoryId: string) => {
    const trimmed = editName.trim();
    if (!trimmed) {
      setError("Category name cannot be empty.");
      return;
    }
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await financeRequestJson<CategoryRecord>(`/api/finance/categories/${categoryId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: trimmed }),
      });
      setEditingId(null);
      setSuccess("Category updated.");
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update category.");
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (category: CategoryRecord) => {
    if (!window.confirm(`Delete category "${category.name}"? Existing transactions keep their category name.`)) {
      return;
    }
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await financeRequestJson<void>(`/api/finance/categories/${category.id}`, {
        method: "DELETE",
      });
      setSuccess(`Deleted category "${category.name}".`);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete category.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: "grid", gap: spacing.lg }}>
      <Card title="Create Custom Category">
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: spacing.sm,
            alignItems: "flex-end",
            marginTop: spacing.sm,
          }}
        >
          <div style={{ flex: "1 1 220px" }}>
            <Input
              label="Category name"
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Groceries, Freelance"
              value={name}
            />
          </div>
          <div>
            <label
              htmlFor="cat-kind-select"
              style={{
                display: "block",
                fontSize: typography.caption.fontSize,
                color: colors.muted,
                marginBottom: 4,
              }}
            >
              Type
            </label>
            <select
              id="cat-kind-select"
              onChange={(e) => setKind(e.target.value as TransactionType)}
              style={{
                backgroundColor: colors.elevated,
                color: colors.text,
                border: `1px solid ${colors.border}`,
                borderRadius: radius.md,
                padding: "10px 12px",
                minHeight: 44,
              }}
              value={kind}
            >
              <option value="expense">Expense</option>
              <option value="income">Income</option>
            </select>
          </div>
          <Button
            disabled={busy}
            leadingIcon={<Plus size={14} />}
            onPress={() => void handleCreate()}
            size="sm"
          >
            Add category
          </Button>
        </div>
        {error && (
          <div style={{ marginTop: spacing.sm, color: colors.error, fontSize: typography.body.fontSize }}>
            {error}
          </div>
        )}
        {success && (
          <div style={{ marginTop: spacing.sm, color: colors.success, fontSize: typography.body.fontSize }}>
            {success}
          </div>
        )}
      </Card>

      {loading ? (
        <Card>
          <LoadingIndicator label="Loading categories..." />
        </Card>
      ) : (
        <>
          <Card title="Your Custom Categories">
            {userCategories.length === 0 ? (
              <EmptyState
                description="Create custom categories above to organize your personal income and expenses."
                icon={<Tag color={colors.primary} size={24} />}
                title="No custom categories yet"
              />
            ) : (
              <div style={{ display: "grid", gap: spacing.xs, marginTop: spacing.sm }}>
                {userCategories.map((cat) => (
                  <div
                    key={cat.id}
                    style={{
                      display: "flex",
                      flexWrap: "wrap",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: spacing.sm,
                      padding: spacing.sm,
                      borderRadius: radius.md,
                      backgroundColor: colors.elevated,
                    }}
                  >
                    {editingId === cat.id ? (
                      <div style={{ display: "flex", gap: spacing.xs, flex: 1, alignItems: "flex-end" }}>
                        <Input
                          label="Rename category"
                          onChange={(e) => setEditName(e.target.value)}
                          value={editName}
                        />
                        <Button disabled={busy} onPress={() => void handleRename(cat.id)} size="sm">
                          Save
                        </Button>
                        <Button onPress={() => setEditingId(null)} size="sm" variant="ghost">
                          Cancel
                        </Button>
                      </div>
                    ) : (
                      <>
                        <div style={{ display: "flex", alignItems: "center", gap: spacing.sm }}>
                          <span style={{ fontWeight: 600, color: colors.text }}>{cat.name}</span>
                          <Badge variant={cat.kind === "income" ? "success" : "neutral"}>
                            {cat.kind}
                          </Badge>
                        </div>
                        <div style={{ display: "flex", gap: spacing.xs }}>
                          <Button
                            disabled={busy}
                            leadingIcon={<Edit3 size={14} />}
                            onPress={() => {
                              setEditingId(cat.id);
                              setEditName(cat.name);
                            }}
                            size="sm"
                            variant="secondary"
                          >
                            Rename
                          </Button>
                          <Button
                            disabled={busy}
                            leadingIcon={<Trash2 size={14} />}
                            onPress={() => void handleDelete(cat)}
                            size="sm"
                            variant="outline"
                          >
                            Delete
                          </Button>
                        </div>
                      </>
                    )}
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card title="System Categories (Read-only)">
            {systemCategories.length === 0 ? (
              <div style={{ color: colors.muted, fontSize: typography.body.fontSize }}>
                No system categories configured.
              </div>
            ) : (
              <div style={{ display: "flex", flexWrap: "wrap", gap: spacing.xs, marginTop: spacing.sm }}>
                {systemCategories.map((cat) => (
                  <div
                    key={cat.id}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 6,
                      padding: "6px 10px",
                      borderRadius: radius.md,
                      backgroundColor: colors.elevated,
                      border: `1px solid ${colors.border}`,
                      fontSize: typography.caption.fontSize,
                      color: colors.muted,
                    }}
                  >
                    <Lock size={12} />
                    <span style={{ color: colors.text }}>{cat.name}</span>
                    <Badge variant="neutral">{cat.kind}</Badge>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
