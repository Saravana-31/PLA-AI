"use client";

import { useCallback, useEffect, useState } from "react";
import { Edit3, FileSpreadsheet, Plus, Receipt, RefreshCw, Trash2 } from "lucide-react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, Card, EmptyState, Input, LoadingIndicator } from "../ui";
import { CsvImportPanel } from "./CsvImportPanel";
import {
  financeRequestJson,
  formatMoney,
  isValidDecimalInput,
  type CategoryRecord,
  type TransactionListResponse,
  type TransactionRecord,
  type TransactionType,
} from "../../lib/finance/types";

interface TransactionsPanelProps {
  categories: CategoryRecord[];
  onDataChanged: () => void;
}

const PAGE_SIZE = 15;

export function TransactionsPanel({ categories, onDataChanged }: TransactionsPanelProps) {
  const [items, setItems] = useState<TransactionRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Create / Edit form state
  const [showForm, setShowForm] = useState(false);
  const [showCsvImport, setShowCsvImport] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [txType, setTxType] = useState<TransactionType>("expense");
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [selectedCategoryId, setSelectedCategoryId] = useState("");
  const [customCategoryName, setCustomCategoryName] = useState("");
  const [description, setDescription] = useState("");
  const [occurredDate, setOccurredDate] = useState(() => new Date().toISOString().slice(0, 10));

  const loadTransactions = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({
        limit: String(PAGE_SIZE),
        offset: String(offset),
      });
      if (typeFilter !== "all") params.set("type", typeFilter);
      if (categoryFilter.trim()) params.set("category_name", categoryFilter.trim());
      if (dateFrom) params.set("date_from", `${dateFrom}T00:00:00Z`);
      if (dateTo) params.set("date_to", `${dateTo}T23:59:59Z`);
      const res = await financeRequestJson<TransactionListResponse>(
        `/api/finance/transactions?${params.toString()}`,
      );
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load transactions.");
    } finally {
      setLoading(false);
    }
  }, [categoryFilter, dateFrom, dateTo, offset, typeFilter]);

  useEffect(() => {
    void loadTransactions();
  }, [loadTransactions]);

  const resetForm = () => {
    setEditingId(null);
    setTxType("expense");
    setAmount("");
    setCurrency("INR");
    setSelectedCategoryId("");
    setCustomCategoryName("");
    setDescription("");
    setOccurredDate(new Date().toISOString().slice(0, 10));
  };

  const openEdit = (tx: TransactionRecord) => {
    setEditingId(tx.id);
    setTxType(tx.type);
    setAmount(tx.amount);
    setCurrency(tx.currency);
    setSelectedCategoryId(tx.category_id || "");
    setCustomCategoryName(tx.category_id ? "" : tx.category_name);
    setDescription(tx.description || "");
    setOccurredDate(tx.occurred_at.slice(0, 10));
    setShowForm(true);
    setError(null);
    setSuccess(null);
  };

  const handleSubmit = async () => {
    if (!isValidDecimalInput(amount)) {
      setError("Enter a valid positive amount (up to 2 decimal places).");
      return;
    }
    const cleanCurrency = currency.trim().toUpperCase();
    if (!/^[A-Z]{3}$/.test(cleanCurrency)) {
      setError("Currency must be a 3-letter ISO code (e.g. INR, USD).");
      return;
    }
    if (!selectedCategoryId && !customCategoryName.trim()) {
      setError("Select a category or enter a category name.");
      return;
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(occurredDate)) {
      setError("Date must be in YYYY-MM-DD format.");
      return;
    }

    setBusy(true);
    setError(null);
    setSuccess(null);
    const bodyPayload: Record<string, unknown> = {
      type: txType,
      amount: amount.trim(),
      currency: cleanCurrency,
      description: description.trim() || null,
      occurred_at: `${occurredDate}T12:00:00Z`,
    };
    if (selectedCategoryId) {
      bodyPayload.category_id = selectedCategoryId;
    } else {
      bodyPayload.category_name = customCategoryName.trim();
    }

    try {
      if (editingId) {
        await financeRequestJson<TransactionRecord>(`/api/finance/transactions/${editingId}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(bodyPayload),
        });
        setSuccess("Transaction updated.");
      } else {
        await financeRequestJson<TransactionRecord>("/api/finance/transactions", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(bodyPayload),
        });
        setSuccess("Transaction created.");
      }
      setShowForm(false);
      resetForm();
      await loadTransactions();
      onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save transaction.");
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (tx: TransactionRecord) => {
    if (!window.confirm(`Delete ${tx.type} of ${formatMoney(tx.amount, tx.currency)}?`)) {
      return;
    }
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await financeRequestJson<void>(`/api/finance/transactions/${tx.id}`, {
        method: "DELETE",
      });
      setSuccess("Transaction deleted.");
      await loadTransactions();
      onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete transaction.");
    } finally {
      setBusy(false);
    }
  };

  const availableCategories = categories.filter((c) => c.kind === txType);

  return (
    <div style={{ display: "grid", gap: spacing.lg }}>
      {/* Toolbar & Filters */}
      <Card>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: spacing.sm,
            justifyContent: "space-between",
            alignItems: "flex-end",
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", gap: spacing.sm, alignItems: "flex-end" }}>
            <div>
              <label
                htmlFor="tx-type-filter"
                style={{ display: "block", fontSize: typography.caption.fontSize, color: colors.muted, marginBottom: 4 }}
              >
                Type
              </label>
              <select
                id="tx-type-filter"
                onChange={(e) => {
                  setTypeFilter(e.target.value);
                  setOffset(0);
                }}
                style={{
                  backgroundColor: colors.elevated,
                  color: colors.text,
                  border: `1px solid ${colors.border}`,
                  borderRadius: radius.md,
                  padding: "10px 12px",
                  minHeight: 44,
                }}
                value={typeFilter}
              >
                <option value="all">All types</option>
                <option value="income">Income</option>
                <option value="expense">Expense</option>
              </select>
            </div>
            <div style={{ minWidth: 160 }}>
              <Input
                label="Category filter"
                onChange={(e) => {
                  setCategoryFilter(e.target.value);
                  setOffset(0);
                }}
                placeholder="e.g. Food"
                value={categoryFilter}
              />
            </div>
            <div style={{ minWidth: 140 }}>
              <Input
                label="From"
                onChange={(e) => {
                  setDateFrom(e.target.value);
                  setOffset(0);
                }}
                placeholder="YYYY-MM-DD"
                value={dateFrom}
              />
            </div>
            <div style={{ minWidth: 140 }}>
              <Input
                label="To"
                onChange={(e) => {
                  setDateTo(e.target.value);
                  setOffset(0);
                }}
                placeholder="YYYY-MM-DD"
                value={dateTo}
              />
            </div>
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: spacing.xs }}>
            <Button
              leadingIcon={<RefreshCw size={14} />}
              onPress={() => void loadTransactions()}
              size="sm"
              variant="secondary"
            >
              Refresh
            </Button>
            <Button
              leadingIcon={<FileSpreadsheet size={14} />}
              onPress={() => setShowCsvImport((prev) => !prev)}
              size="sm"
              variant="secondary"
            >
              {showCsvImport ? "Close Import" : "Import Statement"}
            </Button>
            <Button
              leadingIcon={<Plus size={14} />}
              onPress={() => {
                resetForm();
                setShowForm((prev) => !prev);
              }}
              size="sm"
            >
              {showForm ? "Close form" : "New transaction"}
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

      {showCsvImport && (
        <CsvImportPanel
          onClose={() => setShowCsvImport(false)}
          onImported={() => {
            setSuccess("CSV statement imported.");
            void loadTransactions();
            onDataChanged();
          }}
        />
      )}

      {/* Create / Edit Form */}
      {showForm && (
        <Card title={editingId ? "Edit Transaction" : "Add Transaction"}>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
              gap: spacing.sm,
              marginTop: spacing.sm,
            }}
          >
            <div>
              <label
                htmlFor="tx-form-type"
                style={{ display: "block", fontSize: typography.caption.fontSize, color: colors.muted, marginBottom: 4 }}
              >
                Type
              </label>
              <select
                id="tx-form-type"
                onChange={(e) => {
                  setTxType(e.target.value as TransactionType);
                  setSelectedCategoryId("");
                }}
                style={{
                  width: "100%",
                  backgroundColor: colors.elevated,
                  color: colors.text,
                  border: `1px solid ${colors.border}`,
                  borderRadius: radius.md,
                  padding: "10px 12px",
                  minHeight: 44,
                }}
                value={txType}
              >
                <option value="expense">Expense</option>
                <option value="income">Income</option>
              </select>
            </div>
            <Input
              label="Amount"
              onChange={(e) => setAmount(e.target.value)}
              placeholder="0.00"
              value={amount}
            />
            <Input
              label="Currency"
              onChange={(e) => setCurrency(e.target.value.toUpperCase())}
              placeholder="INR"
              value={currency}
            />
            <Input
              label="Date (YYYY-MM-DD)"
              onChange={(e) => setOccurredDate(e.target.value)}
              placeholder="YYYY-MM-DD"
              value={occurredDate}
            />
            <div>
              <label
                htmlFor="tx-form-category"
                style={{ display: "block", fontSize: typography.caption.fontSize, color: colors.muted, marginBottom: 4 }}
              >
                Saved category
              </label>
              <select
                id="tx-form-category"
                onChange={(e) => setSelectedCategoryId(e.target.value)}
                style={{
                  width: "100%",
                  backgroundColor: colors.elevated,
                  color: colors.text,
                  border: `1px solid ${colors.border}`,
                  borderRadius: radius.md,
                  padding: "10px 12px",
                  minHeight: 44,
                }}
                value={selectedCategoryId}
              >
                <option value="">Custom category name...</option>
                {availableCategories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            {!selectedCategoryId && (
              <Input
                label="Custom category name"
                onChange={(e) => setCustomCategoryName(e.target.value)}
                placeholder="e.g. Food, Salary"
                value={customCategoryName}
              />
            )}
            <Input
              label="Description (optional)"
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Notes..."
              value={description}
            />
          </div>
          <div style={{ display: "flex", gap: spacing.xs, marginTop: spacing.md }}>
            <Button disabled={busy} onPress={() => void handleSubmit()} size="sm">
              {editingId ? "Save changes" : "Create transaction"}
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

      {/* List */}
      {loading ? (
        <Card>
          <LoadingIndicator label="Loading transactions..." />
        </Card>
      ) : items.length === 0 ? (
        <EmptyState
          action={{
            label: "Add transaction",
            onPress: () => {
              resetForm();
              setShowForm(true);
            },
          }}
          description="No transactions match the current filters."
          icon={<Receipt color={colors.primary} size={28} />}
          title="No transactions found"
        />
      ) : (
        <Card>
          <div style={{ display: "grid", gap: spacing.xs }}>
            {items.map((tx) => (
              <div
                key={tx.id}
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
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: spacing.xs }}>
                    <span style={{ fontWeight: 600, color: colors.text }}>{tx.category_name}</span>
                    <Badge variant={tx.type === "income" ? "success" : "error"}>{tx.type}</Badge>
                  </div>
                  <div style={{ fontSize: typography.caption.fontSize, color: colors.muted, marginTop: 2 }}>
                    {new Date(tx.occurred_at).toLocaleDateString()}
                    {tx.description ? ` · ${tx.description}` : ""}
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: spacing.sm }}>
                  <span
                    style={{
                      fontWeight: 700,
                      color: tx.type === "income" ? colors.success : colors.error,
                    }}
                  >
                    {tx.type === "income" ? "+" : "-"}
                    {formatMoney(tx.amount, tx.currency)}
                  </span>
                  <Button
                    disabled={busy}
                    leadingIcon={<Edit3 size={14} />}
                    onPress={() => openEdit(tx)}
                    size="sm"
                    variant="secondary"
                  >
                    Edit
                  </Button>
                  <Button
                    disabled={busy}
                    leadingIcon={<Trash2 size={14} />}
                    onPress={() => void handleDelete(tx)}
                    size="sm"
                    variant="outline"
                  >
                    Delete
                  </Button>
                </div>
              </div>
            ))}
          </div>

          {/* Pagination */}
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginTop: spacing.md,
              fontSize: typography.caption.fontSize,
              color: colors.muted,
            }}
          >
            <span>
              Showing {offset + 1}–{Math.min(offset + items.length, total)} of {total}
            </span>
            <div style={{ display: "flex", gap: spacing.xs }}>
              <Button
                disabled={offset === 0}
                onPress={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
                size="sm"
                variant="secondary"
              >
                Previous
              </Button>
              <Button
                disabled={offset + PAGE_SIZE >= total}
                onPress={() => setOffset((prev) => prev + PAGE_SIZE)}
                size="sm"
                variant="secondary"
              >
                Next
              </Button>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
