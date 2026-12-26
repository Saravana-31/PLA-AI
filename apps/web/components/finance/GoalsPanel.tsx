"use client";

import { useCallback, useEffect, useState } from "react";
import { Edit3, Plus, RefreshCw, Target, Trash2 } from "lucide-react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, Card, EmptyState, Input, LoadingIndicator } from "../ui";
import {
  financeRequestJson,
  formatMoney,
  isValidDecimalInput,
  type GoalListResponse,
  type GoalRecord,
  type GoalStatus,
} from "../../lib/finance/types";

export function GoalsPanel() {
  const [goals, setGoals] = useState<GoalRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [targetAmount, setTargetAmount] = useState("");
  const [currentAmount, setCurrentAmount] = useState("0.00");
  const [currency, setCurrency] = useState("INR");
  const [targetDate, setTargetDate] = useState("");
  const [status, setStatus] = useState<GoalStatus>("active");

  const loadGoals = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await financeRequestJson<GoalListResponse>("/api/finance/goals");
      setGoals(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load goals.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadGoals();
  }, [loadGoals]);

  const resetForm = () => {
    setEditingId(null);
    setTitle("");
    setTargetAmount("");
    setCurrentAmount("0.00");
    setCurrency("INR");
    setTargetDate("");
    setStatus("active");
  };

  const openEdit = (goal: GoalRecord) => {
    setEditingId(goal.id);
    setTitle(goal.title);
    setTargetAmount(goal.target_amount);
    setCurrentAmount(goal.current_amount);
    setCurrency(goal.currency);
    setTargetDate(goal.target_date || "");
    setStatus(goal.status);
    setShowForm(true);
  };

  const handleSubmit = async () => {
    if (!title.trim()) {
      setError("Goal title is required.");
      return;
    }
    if (!isValidDecimalInput(targetAmount, { allowZero: true }) || !isValidDecimalInput(currentAmount, { allowZero: true })) {
      setError("Amounts must be valid non-negative decimals.");
      return;
    }
    if (targetDate && !/^\d{4}-\d{2}-\d{2}$/.test(targetDate)) {
      setError("Target date must be in YYYY-MM-DD format.");
      return;
    }

    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      if (editingId) {
        await financeRequestJson<GoalRecord>(`/api/finance/goals/${editingId}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            title: title.trim(),
            target_amount: targetAmount.trim(),
            current_amount: currentAmount.trim(),
            target_date: targetDate || null,
            status,
          }),
        });
        setSuccess("Goal updated.");
      } else {
        await financeRequestJson<GoalRecord>("/api/finance/goals", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            title: title.trim(),
            target_amount: targetAmount.trim(),
            current_amount: currentAmount.trim(),
            currency: currency.trim().toUpperCase() || "INR",
            target_date: targetDate || null,
            status,
          }),
        });
        setSuccess("Goal created.");
      }
      setShowForm(false);
      resetForm();
      await loadGoals();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save goal.");
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (goal: GoalRecord) => {
    if (!window.confirm(`Delete financial goal "${goal.title}"?`)) {
      return;
    }
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await financeRequestJson<void>(`/api/finance/goals/${goal.id}`, {
        method: "DELETE",
      });
      setSuccess(`Deleted goal "${goal.title}".`);
      await loadGoals();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete goal.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: "grid", gap: spacing.lg }}>
      <Card>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: spacing.sm }}>
          <div>
            <div style={{ fontWeight: 600, color: colors.text }}>Financial Goals</div>
            <div style={{ fontSize: typography.caption.fontSize, color: colors.muted }}>
              Track savings targets and progress over time.
            </div>
          </div>
          <div style={{ display: "flex", gap: spacing.xs }}>
            <Button
              leadingIcon={<RefreshCw size={14} />}
              onPress={() => void loadGoals()}
              size="sm"
              variant="secondary"
            >
              Refresh
            </Button>
            <Button
              leadingIcon={<Plus size={14} />}
              onPress={() => {
                resetForm();
                setShowForm((prev) => !prev);
              }}
              size="sm"
            >
              {showForm ? "Close form" : "New goal"}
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

      {showForm && (
        <Card title={editingId ? "Edit Financial Goal" : "Create Financial Goal"}>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
              gap: spacing.sm,
              marginTop: spacing.sm,
            }}
          >
            <Input
              label="Goal title"
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Emergency Fund"
              value={title}
            />
            <Input
              label="Target amount"
              onChange={(e) => setTargetAmount(e.target.value)}
              placeholder="50000.00"
              value={targetAmount}
            />
            <Input
              label="Current amount"
              onChange={(e) => setCurrentAmount(e.target.value)}
              placeholder="0.00"
              value={currentAmount}
            />
            {!editingId && (
              <Input
                label="Currency"
                onChange={(e) => setCurrency(e.target.value.toUpperCase())}
                value={currency}
              />
            )}
            <Input
              label="Target date (optional)"
              onChange={(e) => setTargetDate(e.target.value)}
              placeholder="YYYY-MM-DD"
              value={targetDate}
            />
            <div>
              <label
                htmlFor="goal-status-select"
                style={{ display: "block", fontSize: typography.caption.fontSize, color: colors.muted, marginBottom: 4 }}
              >
                Status
              </label>
              <select
                id="goal-status-select"
                onChange={(e) => setStatus(e.target.value as GoalStatus)}
                style={{
                  width: "100%",
                  backgroundColor: colors.elevated,
                  color: colors.text,
                  border: `1px solid ${colors.border}`,
                  borderRadius: radius.md,
                  padding: "10px 12px",
                  minHeight: 44,
                }}
                value={status}
              >
                <option value="active">Active</option>
                <option value="completed">Completed</option>
                <option value="archived">Archived</option>
              </select>
            </div>
          </div>
          <div style={{ display: "flex", gap: spacing.xs, marginTop: spacing.md }}>
            <Button disabled={busy} onPress={() => void handleSubmit()} size="sm">
              {editingId ? "Save goal" : "Create goal"}
            </Button>
            <Button
              onPress={() => {
                setShowForm(false);
                resetForm();
              }}
              size="sm"
              variant="secondary"
            >
              Cancel
            </Button>
          </div>
        </Card>
      )}

      {loading ? (
        <Card>
          <LoadingIndicator label="Loading financial goals..." />
        </Card>
      ) : goals.length === 0 ? (
        <EmptyState
          action={{
            label: "Create goal",
            onPress: () => {
              resetForm();
              setShowForm(true);
            },
          }}
          description="Set savings milestones and monitor your progress."
          icon={<Target color={colors.primary} size={28} />}
          title="No financial goals yet"
        />
      ) : (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
            gap: spacing.md,
          }}
        >
          {goals.map((g) => {
            const pct = Math.min(100, Number(g.progress_percentage) || 0);
            return (
              <Card key={g.id}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: spacing.xs }}>
                  <span style={{ fontWeight: 600, fontSize: typography.heading3.fontSize, color: colors.text }}>
                    {g.title}
                  </span>
                  <Badge
                    variant={
                      g.status === "completed"
                        ? "success"
                        : g.status === "active"
                          ? "info"
                          : "neutral"
                    }
                  >
                    {g.status}
                  </Badge>
                </div>
                <div style={{ fontSize: typography.caption.fontSize, color: colors.muted, marginTop: 4 }}>
                  {formatMoney(g.current_amount, g.currency)} of {formatMoney(g.target_amount, g.currency)} ({g.progress_percentage}%)
                  {g.target_date ? ` · Target ${g.target_date}` : ""}
                </div>
                <div
                  style={{
                    height: 8,
                    backgroundColor: colors.elevated,
                    borderRadius: radius.sm,
                    overflow: "hidden",
                    marginTop: spacing.sm,
                  }}
                >
                  <div
                    style={{
                      height: "100%",
                      width: `${pct}%`,
                      backgroundColor: g.status === "completed" ? colors.success : colors.primary,
                    }}
                  />
                </div>
                <div style={{ display: "flex", gap: spacing.xs, marginTop: spacing.md }}>
                  <Button
                    disabled={busy}
                    leadingIcon={<Edit3 size={14} />}
                    onPress={() => openEdit(g)}
                    size="sm"
                    variant="secondary"
                  >
                    Edit
                  </Button>
                  <Button
                    disabled={busy}
                    leadingIcon={<Trash2 size={14} />}
                    onPress={() => void handleDelete(g)}
                    size="sm"
                    variant="outline"
                  >
                    Delete
                  </Button>
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
