"use client";

import { useCallback, useEffect, useState } from "react";
import { Edit3, PieChart, Plus, RefreshCw, Trash2 } from "lucide-react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, Card, EmptyState, Input, LoadingIndicator } from "../ui";
import {
  financeRequestJson,
  formatMoney,
  isValidDecimalInput,
  type BudgetListResponse,
  type BudgetRecord,
  type CategoryRecord,
} from "../../lib/finance/types";

interface BudgetsPanelProps {
  categories: CategoryRecord[];
  refreshToken: number;
  onDataChanged: () => void;
}

interface AllocationDraft {
  category_name: string;
  percentage: string;
}

export function BudgetsPanel({ categories, refreshToken, onDataChanged }: BudgetsPanelProps) {
  const [budgets, setBudgets] = useState<BudgetRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("Monthly Budget");
  const [totalAmount, setTotalAmount] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [allocations, setAllocations] = useState<AllocationDraft[]>([
    { category_name: "Needs", percentage: "50" },
    { category_name: "Wants", percentage: "30" },
    { category_name: "Savings", percentage: "20" },
  ]);

  const [editingBudget, setEditingBudget] = useState<BudgetRecord | null>(null);
  const [editName, setEditName] = useState("");
  const [editTotal, setEditTotal] = useState("");
  const [editStart, setEditStart] = useState("");
  const [editEnd, setEditEnd] = useState("");

  const loadBudgets = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await financeRequestJson<BudgetListResponse>("/api/finance/budgets");
      setBudgets(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load budgets.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBudgets();
  }, [loadBudgets, refreshToken]);

  const handleCreate = async () => {
    if (!name.trim()) {
      setError("Budget name is required.");
      return;
    }
    if (!isValidDecimalInput(totalAmount)) {
      setError("Total amount must be a positive number.");
      return;
    }
    if (periodStart && periodEnd && periodEnd < periodStart) {
      setError("Period end date cannot precede period start date.");
      return;
    }
    const cleanAllocs = allocations
      .filter((a) => a.category_name.trim() && a.percentage.trim())
      .map((a) => ({
        category_name: a.category_name.trim(),
        percentage: a.percentage.trim(),
      }));
    const totalPct = cleanAllocs.reduce((sum, a) => sum + (Number(a.percentage) || 0), 0);
    if (totalPct > 100) {
      setError("Total allocation percentage cannot exceed 100%.");
      return;
    }

    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await financeRequestJson<BudgetRecord>("/api/finance/budgets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: name.trim(),
          total_amount: totalAmount.trim(),
          currency: currency.trim().toUpperCase() || "INR",
          period_start: periodStart || null,
          period_end: periodEnd || null,
          is_active: true,
          allocations: cleanAllocs,
        }),
      });
      setShowCreate(false);
      setTotalAmount("");
      setSuccess("Budget created.");
      await loadBudgets();
      onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create budget.");
    } finally {
      setBusy(false);
    }
  };

  const handleUpdateMetadata = async () => {
    if (!editingBudget) return;
    if (!editName.trim() || !isValidDecimalInput(editTotal)) {
      setError("Enter a valid budget name and positive total amount.");
      return;
    }
    if (editStart && editEnd && editEnd < editStart) {
      setError("Period end date cannot precede period start date.");
      return;
    }

    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await financeRequestJson<BudgetRecord>(`/api/finance/budgets/${editingBudget.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: editName.trim(),
          total_amount: editTotal.trim(),
          period_start: editStart || null,
          period_end: editEnd || null,
        }),
      });
      setEditingBudget(null);
      setSuccess("Budget metadata updated.");
      await loadBudgets();
      onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update budget.");
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (budget: BudgetRecord) => {
    if (!window.confirm(`Delete budget "${budget.name}"? Your transactions will not be deleted.`)) {
      return;
    }
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await financeRequestJson<void>(`/api/finance/budgets/${budget.id}`, {
        method: "DELETE",
      });
      setSuccess(`Deleted budget "${budget.name}".`);
      await loadBudgets();
      onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete budget.");
    } finally {
      setBusy(false);
    }
  };

  const expenseCategoryHints = categories.filter((c) => c.kind === "expense").map((c) => c.name);

  return (
    <div style={{ display: "grid", gap: spacing.lg }}>
      <Card>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: spacing.sm }}>
          <div>
            <div style={{ fontWeight: 600, color: colors.text }}>Budgets & Allocations</div>
            <div style={{ fontSize: typography.caption.fontSize, color: colors.muted }}>
              Track spending against category targets. Existing allocations are preserved on metadata edits.
            </div>
          </div>
          <div style={{ display: "flex", gap: spacing.xs }}>
            <Button
              leadingIcon={<RefreshCw size={14} />}
              onPress={() => void loadBudgets()}
              size="sm"
              variant="secondary"
            >
              Refresh
            </Button>
            <Button
              leadingIcon={<Plus size={14} />}
              onPress={() => setShowCreate((prev) => !prev)}
              size="sm"
            >
              {showCreate ? "Close form" : "New budget"}
            </Button>
          </div>
        </div>
      </Card>

      {error && (
        <Card>
          <div style={{ color: colors.error, fontSize: typography.body.fontSize }}>{error}</div>
        </Card>
      )}
      {success && (
        <Card>
          <div style={{ color: colors.success, fontSize: typography.body.fontSize }}>{success}</div>
        </Card>
      )}

      {showCreate && (
        <Card title="Create Budget">
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
              gap: spacing.sm,
              marginTop: spacing.sm,
            }}
          >
            <Input label="Budget name" onChange={(e) => setName(e.target.value)} value={name} />
            <Input
              label="Total amount"
              onChange={(e) => setTotalAmount(e.target.value)}
              placeholder="10000.00"
              value={totalAmount}
            />
            <Input
              label="Currency"
              onChange={(e) => setCurrency(e.target.value.toUpperCase())}
              value={currency}
            />
            <Input
              label="Period start (optional)"
              onChange={(e) => setPeriodStart(e.target.value)}
              placeholder="YYYY-MM-DD"
              value={periodStart}
            />
            <Input
              label="Period end (optional)"
              onChange={(e) => setPeriodEnd(e.target.value)}
              placeholder="YYYY-MM-DD"
              value={periodEnd}
            />
          </div>

          <div style={{ marginTop: spacing.md, display: "grid", gap: spacing.xs }}>
            <div style={{ fontWeight: 600, fontSize: typography.body.fontSize, color: colors.text }}>
              Category Allocations (Total ≤ 100%)
            </div>
            {expenseCategoryHints.length > 0 && (
              <div style={{ fontSize: typography.caption.fontSize, color: colors.muted }}>
                Available expense categories: {expenseCategoryHints.join(", ")}
              </div>
            )}
            {allocations.map((alloc, idx) => (
              <div
                key={idx}
                style={{ display: "flex", flexWrap: "wrap", gap: spacing.xs, alignItems: "flex-end" }}
              >
                <div style={{ flex: "1 1 180px" }}>
                  <Input
                    label="Category"
                    onChange={(e) =>
                      setAllocations((prev) =>
                        prev.map((item, i) => (i === idx ? { ...item, category_name: e.target.value } : item)),
                      )
                    }
                    value={alloc.category_name}
                  />
                </div>
                <div style={{ width: 120 }}>
                  <Input
                    label="Percent %"
                    onChange={(e) =>
                      setAllocations((prev) =>
                        prev.map((item, i) => (i === idx ? { ...item, percentage: e.target.value } : item)),
                      )
                    }
                    value={alloc.percentage}
                  />
                </div>
                <Button
                  onPress={() => setAllocations((prev) => prev.filter((_, i) => i !== idx))}
                  size="sm"
                  variant="ghost"
                >
                  Remove
                </Button>
              </div>
            ))}
            <div>
              <Button
                onPress={() =>
                  setAllocations((prev) => [...prev, { category_name: "", percentage: "0" }])
                }
                size="sm"
                variant="outline"
              >
                Add allocation row
              </Button>
            </div>
          </div>

          <div style={{ display: "flex", gap: spacing.xs, marginTop: spacing.md }}>
            <Button disabled={busy} onPress={() => void handleCreate()} size="sm">
              Create budget
            </Button>
            <Button onPress={() => setShowCreate(false)} size="sm" variant="secondary">
              Cancel
            </Button>
          </div>
        </Card>
      )}

      {editingBudget && (
        <Card title={`Edit Budget Metadata: ${editingBudget.name}`}>
          <div style={{ fontSize: typography.caption.fontSize, color: colors.warning, marginTop: 4 }}>
            Note: Updating metadata preserves existing allocations; the current PATCH API does not modify allocation splits.
          </div>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
              gap: spacing.sm,
              marginTop: spacing.sm,
            }}
          >
            <Input label="Name" onChange={(e) => setEditName(e.target.value)} value={editName} />
            <Input
              label="Total amount"
              onChange={(e) => setEditTotal(e.target.value)}
              value={editTotal}
            />
            <Input
              label="Period start"
              onChange={(e) => setEditStart(e.target.value)}
              placeholder="YYYY-MM-DD"
              value={editStart}
            />
            <Input
              label="Period end"
              onChange={(e) => setEditEnd(e.target.value)}
              placeholder="YYYY-MM-DD"
              value={editEnd}
            />
          </div>
          <div style={{ display: "flex", gap: spacing.xs, marginTop: spacing.md }}>
            <Button disabled={busy} onPress={() => void handleUpdateMetadata()} size="sm">
              Save metadata
            </Button>
            <Button onPress={() => setEditingBudget(null)} size="sm" variant="secondary">
              Cancel
            </Button>
          </div>
        </Card>
      )}

      {loading ? (
        <Card>
          <LoadingIndicator label="Loading budgets..." />
        </Card>
      ) : budgets.length === 0 ? (
        <EmptyState
          action={{ label: "Create budget", onPress: () => setShowCreate(true) }}
          description="Set spending limits and track category utilization."
          icon={<PieChart color={colors.primary} size={28} />}
          title="No budgets created yet"
        />
      ) : (
        <div style={{ display: "grid", gap: spacing.md }}>
          {budgets.map((b) => {
            const pctUsed = Math.min(100, Number(b.percentage_used) || 0);
            const overBudget = Number(b.remaining_amount) < 0;
            return (
              <Card key={b.id}>
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: spacing.sm,
                  }}
                >
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: spacing.xs }}>
                      <span style={{ fontSize: typography.heading3.fontSize, fontWeight: 600, color: colors.text }}>
                        {b.name}
                      </span>
                      <Badge variant={b.is_active ? "success" : "neutral"}>
                        {b.is_active ? "Active" : "Inactive"}
                      </Badge>
                    </div>
                    <div style={{ fontSize: typography.caption.fontSize, color: colors.muted, marginTop: 2 }}>
                      {b.period_start || "Open start"} → {b.period_end || "Open end"} · Total{" "}
                      {formatMoney(b.total_amount, b.currency)}
                    </div>
                  </div>
                  <div style={{ display: "flex", gap: spacing.xs }}>
                    <Button
                      disabled={busy}
                      leadingIcon={<Edit3 size={14} />}
                      onPress={() => {
                        setEditingBudget(b);
                        setEditName(b.name);
                        setEditTotal(b.total_amount);
                        setEditStart(b.period_start || "");
                        setEditEnd(b.period_end || "");
                      }}
                      size="sm"
                      variant="secondary"
                    >
                      Edit
                    </Button>
                    <Button
                      disabled={busy}
                      leadingIcon={<Trash2 size={14} />}
                      onPress={() => void handleDelete(b)}
                      size="sm"
                      variant="outline"
                    >
                      Delete
                    </Button>
                  </div>
                </div>

                {/* Overall progress */}
                <div style={{ marginTop: spacing.md }}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      fontSize: typography.caption.fontSize,
                      marginBottom: 4,
                    }}
                  >
                    <span style={{ color: colors.text }}>
                      Spent {formatMoney(b.spent_amount, b.currency)} ({b.percentage_used}%)
                    </span>
                    <span style={{ color: overBudget ? colors.error : colors.success }}>
                      Remaining {formatMoney(b.remaining_amount, b.currency)}
                    </span>
                  </div>
                  <div
                    style={{
                      height: 10,
                      backgroundColor: colors.elevated,
                      borderRadius: radius.sm,
                      overflow: "hidden",
                    }}
                  >
                    <div
                      style={{
                        height: "100%",
                        width: `${pctUsed}%`,
                        backgroundColor: overBudget ? colors.error : colors.primary,
                      }}
                    />
                  </div>
                </div>

                {/* Allocations */}
                {b.allocations.length > 0 && (
                  <div style={{ display: "grid", gap: spacing.xs, marginTop: spacing.md }}>
                    {b.allocations.map((alloc, i) => (
                      <div
                        key={alloc.id || `${b.id}-${i}`}
                        style={{
                          padding: spacing.sm,
                          borderRadius: radius.md,
                          backgroundColor: colors.elevated,
                          display: "grid",
                          gap: 4,
                        }}
                      >
                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            fontSize: typography.caption.fontSize,
                          }}
                        >
                          <span style={{ fontWeight: 600, color: colors.text }}>
                            {alloc.category_name} ({alloc.percentage}%)
                          </span>
                          <span style={{ color: colors.muted }}>
                            {formatMoney(alloc.spent_amount, b.currency)} /{" "}
                            {formatMoney(alloc.allocated_amount, b.currency)} ({alloc.percentage_used}%)
                          </span>
                        </div>
                        <div
                          style={{
                            height: 6,
                            backgroundColor: colors.surface,
                            borderRadius: radius.sm,
                            overflow: "hidden",
                          }}
                        >
                          <div
                            style={{
                              height: "100%",
                              width: `${Math.min(100, Number(alloc.percentage_used) || 0)}%`,
                              backgroundColor:
                                Number(alloc.remaining_amount) < 0 ? colors.error : colors.success,
                            }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
