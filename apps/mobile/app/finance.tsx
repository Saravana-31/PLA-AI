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
import {
  AlertTriangle,
  Camera,
  Edit3,
  FileSpreadsheet,
  Lock,
  PieChart,
  Plus,
  Receipt,
  Tag,
  Target,
  Trash2,
  Wallet,
} from "lucide-react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { useAuth } from "../contexts/AuthContext";
import { Badge, Button, Card, EmptyState, Input, LoadingIndicator } from "../components/ui";
import { BillScannerPanel } from "../components/finance/BillScannerPanel";
import { CsvImportPanel } from "../components/finance/CsvImportPanel";
import { PageContainer } from "../components/layout/PageContainer";
import { PageHeading } from "../components/layout/PageHeading";
import type { ExtractedBillDetails } from "../lib/bill-ocr";
import {
  createBudget,
  createCategory,
  createGoal,
  createTransaction,
  deleteBudget,
  deleteCategory,
  deleteGoal,
  deleteTransaction,
  formatMoney,
  getFinanceAlerts,
  getFinanceDashboard,
  isValidDecimalInput,
  listBudgets,
  listCategories,
  listGoals,
  listTransactions,
  updateBudget,
  updateCategory,
  updateGoal,
  updateTransaction,
  type BudgetRecord,
  type CategoryRecord,
  type FinanceAlertRecord,
  type FinanceDashboardResponse,
  type GoalRecord,
  type GoalStatus,
  type TransactionRecord,
  type TransactionType,
} from "../lib/finance-api";

type FinanceTab = "overview" | "transactions" | "budgets" | "goals" | "categories";

const PAGE_SIZE = 15;

export default function FinanceScreen() {
  const { session } = useAuth();
  const token = session?.access_token ?? "";

  const [activeTab, setActiveTab] = useState<FinanceTab>("overview");
  const [refreshing, setRefreshing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Shared state
  const [dashboard, setDashboard] = useState<FinanceDashboardResponse | null>(null);
  const [alerts, setAlerts] = useState<FinanceAlertRecord[]>([]);
  const [categories, setCategories] = useState<CategoryRecord[]>([]);
  const [transactions, setTransactions] = useState<TransactionRecord[]>([]);
  const [txTotal, setTxTotal] = useState(0);
  const [txOffset, setTxOffset] = useState(0);
  const [budgets, setBudgets] = useState<BudgetRecord[]>([]);
  const [goals, setGoals] = useState<GoalRecord[]>([]);

  // Dashboard date filters (draft inputs vs applied complete dates)
  const [dashFromInput, setDashFromInput] = useState("");
  const [dashToInput, setDashToInput] = useState("");
  const [dashFrom, setDashFrom] = useState("");
  const [dashTo, setDashTo] = useState("");

  // Transaction filters & form
  const [txTypeFilter, setTxTypeFilter] = useState<"all" | TransactionType>("all");
  const [txCatInput, setTxCatInput] = useState("");
  const [txCatFilter, setTxCatFilter] = useState("");
  const [txDateFromInput, setTxDateFromInput] = useState("");
  const [txDateToInput, setTxDateToInput] = useState("");
  const [txDateFrom, setTxDateFrom] = useState("");
  const [txDateTo, setTxDateTo] = useState("");
  const [showTxForm, setShowTxForm] = useState(false);
  const [editingTxId, setEditingTxId] = useState<string | null>(null);
  const [txType, setTxType] = useState<TransactionType>("expense");
  const [txAmount, setTxAmount] = useState("");
  const [txCurrency, setTxCurrency] = useState("INR");
  const [txCategoryId, setTxCategoryId] = useState<string>("");
  const [txCategoryName, setTxCategoryName] = useState("");
  const [txDescription, setTxDescription] = useState("");
  const [txDate, setTxDate] = useState(() => new Date().toISOString().slice(0, 10));

  // Bill scanner & CSV import state
  const [showScanner, setShowScanner] = useState(false);
  const [showCsvImport, setShowCsvImport] = useState(false);

  // Budget form
  const [showBudgetForm, setShowBudgetForm] = useState(false);
  const [editingBudget, setEditingBudget] = useState<BudgetRecord | null>(null);
  const [budgetName, setBudgetName] = useState("Monthly Budget");
  const [budgetTotal, setBudgetTotal] = useState("");
  const [budgetCurrency, setBudgetCurrency] = useState("INR");
  const [budgetStart, setBudgetStart] = useState("");
  const [budgetEnd, setBudgetEnd] = useState("");
  const [allocations, setAllocations] = useState<{ category_name: string; percentage: string }[]>([
    { category_name: "Needs", percentage: "50" },
    { category_name: "Wants", percentage: "30" },
    { category_name: "Savings", percentage: "20" },
  ]);

  // Goal form
  const [showGoalForm, setShowGoalForm] = useState(false);
  const [editingGoalId, setEditingGoalId] = useState<string | null>(null);
  const [goalTitle, setGoalTitle] = useState("");
  const [goalTarget, setGoalTarget] = useState("");
  const [goalCurrent, setGoalCurrent] = useState("0.00");
  const [goalCurrency, setGoalCurrency] = useState("INR");
  const [goalDate, setGoalDate] = useState("");
  const [goalStatus, setGoalStatus] = useState<GoalStatus>("active");

  // Category form
  const [catName, setCatName] = useState("");
  const [catKind, setCatKind] = useState<TransactionType>("expense");
  const [editingCatId, setEditingCatId] = useState<string | null>(null);
  const [editCatName, setEditCatName] = useState("");

  const loadAll = useCallback(
    async (isRefresh = false) => {
      if (!token) return;
      if (isRefresh) setRefreshing(true);
      else setLoading(true);
      setError(null);
      try {
        const [dashRes, catRes, txRes, budRes, goalRes, alertsRes] = await Promise.all([
          getFinanceDashboard(token, {
            date_from: dashFrom ? `${dashFrom}T00:00:00Z` : undefined,
            date_to: dashTo ? `${dashTo}T23:59:59Z` : undefined,
            recent_limit: 5,
          }),
          listCategories(token),
          listTransactions(token, {
            limit: PAGE_SIZE,
            offset: txOffset,
            type: txTypeFilter === "all" ? undefined : txTypeFilter,
            category_name: txCatFilter.trim() || undefined,
            date_from: txDateFrom ? `${txDateFrom}T00:00:00Z` : undefined,
            date_to: txDateTo ? `${txDateTo}T23:59:59Z` : undefined,
          }),
          listBudgets(token),
          listGoals(token),
          getFinanceAlerts(token).catch(() => ({ items: [] })),
        ]);
        setDashboard(dashRes);
        setCategories(catRes.items);
        setTransactions(txRes.items);
        setTxTotal(txRes.total);
        setBudgets(budRes.items);
        setGoals(goalRes.items);
        setAlerts(alertsRes.items);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load finance data.");
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [dashFrom, dashTo, token, txCatFilter, txDateFrom, txDateTo, txOffset, txTypeFilter],
  );

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  // Debounce category search so typing does not reload on every character
  useEffect(() => {
    const timer = setTimeout(() => {
      const trimmed = txCatInput.trim();
      if (trimmed !== txCatFilter) {
        setTxCatFilter(trimmed);
        setTxOffset(0);
      }
    }, 450);
    return () => clearTimeout(timer);
  }, [txCatFilter, txCatInput]);

  const handleDateFilterChange = (
    rawValue: string,
    setInput: (val: string) => void,
    setApplied: (val: string) => void,
    resetOffset = false,
  ) => {
    setInput(rawValue);
    const trimmed = rawValue.trim();
    if (trimmed === "" || /^\d{4}-\d{2}-\d{2}$/.test(trimmed)) {
      setApplied(trimmed);
      if (resetOffset) setTxOffset(0);
    }
  };

  const handleSaveTransaction = async () => {
    if (submitting) return;
    if (!isValidDecimalInput(txAmount)) {
      setError("Enter a valid positive amount (up to 2 decimals).");
      return;
    }
    const cleanCurr = txCurrency.trim().toUpperCase();
    if (!/^[A-Z]{3}$/.test(cleanCurr)) {
      setError("Currency must be a 3-letter ISO code (e.g. INR).");
      return;
    }
    if (!txCategoryId && !txCategoryName.trim()) {
      setError("Select or enter a category.");
      return;
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(txDate)) {
      setError("Date must be YYYY-MM-DD.");
      return;
    }

    setSubmitting(true);
    setError(null);
    setSuccess(null);
    try {
      const payload = {
        type: txType,
        amount: txAmount.trim(),
        currency: cleanCurr,
        category_id: txCategoryId || null,
        category_name: txCategoryId ? null : txCategoryName.trim(),
        description: txDescription.trim() || null,
        occurred_at: `${txDate}T12:00:00Z`,
      };
      if (editingTxId) {
        await updateTransaction(token, editingTxId, payload);
        setSuccess("Transaction updated.");
      } else {
        await createTransaction(token, payload);
        setSuccess("Transaction created.");
      }
      setShowTxForm(false);
      setEditingTxId(null);
      setTxAmount("");
      setTxDescription("");
      await loadAll(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save transaction.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteTransaction = (tx: TransactionRecord) => {
    Alert.alert("Delete transaction", `Delete ${tx.type} of ${formatMoney(tx.amount, tx.currency)}?`, [
      { text: "Cancel", style: "cancel" },
      {
        text: "Delete",
        style: "destructive",
        onPress: () => {
          void (async () => {
            setSubmitting(true);
            try {
              await deleteTransaction(token, tx.id);
              setSuccess("Transaction deleted.");
              await loadAll(true);
            } catch (err) {
              setError(err instanceof Error ? err.message : "Delete failed.");
            } finally {
              setSubmitting(false);
            }
          })();
        },
      },
    ]);
  };

  const handleApplyScannedBill = (
    parsed: ExtractedBillDetails,
    selectedAmount: string | null,
  ) => {
    const finalAmount = selectedAmount ?? parsed.amount;
    if (finalAmount) setTxAmount(finalAmount);
    setTxCurrency(parsed.currency || "INR");
    if (parsed.date) setTxDate(parsed.date);
    const exactMatch = categories.find(
      (c) => c.kind === "expense" && c.name.toLowerCase() === parsed.category.toLowerCase(),
    );
    if (exactMatch) {
      setTxCategoryId(exactMatch.id);
      setTxCategoryName(exactMatch.name);
    } else {
      setTxCategoryId("");
      setTxCategoryName(parsed.category);
    }
    if (parsed.description) setTxDescription(parsed.description);
    setTxType("expense");
    setEditingTxId(null);
    setShowTxForm(true);
    setShowScanner(false);
    setSuccess("Scanned bill prefilled. Review and confirm all fields before saving.");
  };

  const handleSaveBudget = async () => {
    if (submitting) return;
    if (!budgetName.trim() || !isValidDecimalInput(budgetTotal)) {
      setError("Enter a valid budget name and positive total amount.");
      return;
    }
    if (budgetStart && budgetEnd && budgetEnd < budgetStart) {
      setError("Period end cannot precede period start.");
      return;
    }

    setSubmitting(true);
    setError(null);
    setSuccess(null);
    try {
      if (editingBudget) {
        await updateBudget(token, editingBudget.id, {
          name: budgetName.trim(),
          total_amount: budgetTotal.trim(),
          period_start: budgetStart || null,
          period_end: budgetEnd || null,
        });
        setSuccess("Budget metadata updated.");
      } else {
        const cleanAllocs = allocations
          .filter((a) => a.category_name.trim() && a.percentage.trim())
          .map((a) => ({ category_name: a.category_name.trim(), percentage: a.percentage.trim() }));
        const totalPct = cleanAllocs.reduce((sum, a) => sum + (Number(a.percentage) || 0), 0);
        if (totalPct > 100) {
          setError("Allocation percentages cannot exceed 100%.");
          setSubmitting(false);
          return;
        }
        await createBudget(token, {
          name: budgetName.trim(),
          total_amount: budgetTotal.trim(),
          currency: budgetCurrency.trim().toUpperCase() || "INR",
          period_start: budgetStart || null,
          period_end: budgetEnd || null,
          is_active: true,
          allocations: cleanAllocs,
        });
        setSuccess("Budget created.");
      }
      setShowBudgetForm(false);
      setEditingBudget(null);
      setBudgetTotal("");
      await loadAll(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save budget.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteBudget = (b: BudgetRecord) => {
    Alert.alert("Delete budget", `Delete "${b.name}"? Transactions will not be deleted.`, [
      { text: "Cancel", style: "cancel" },
      {
        text: "Delete",
        style: "destructive",
        onPress: () => {
          void (async () => {
            setSubmitting(true);
            try {
              await deleteBudget(token, b.id);
              setSuccess("Budget deleted.");
              await loadAll(true);
            } catch (err) {
              setError(err instanceof Error ? err.message : "Delete failed.");
            } finally {
              setSubmitting(false);
            }
          })();
        },
      },
    ]);
  };

  const handleSaveGoal = async () => {
    if (submitting) return;
    if (!goalTitle.trim()) {
      setError("Goal title is required.");
      return;
    }
    if (
      !isValidDecimalInput(goalTarget, { allowZero: true }) ||
      !isValidDecimalInput(goalCurrent, { allowZero: true })
    ) {
      setError("Amounts must be non-negative decimals.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setSuccess(null);
    try {
      if (editingGoalId) {
        await updateGoal(token, editingGoalId, {
          title: goalTitle.trim(),
          target_amount: goalTarget.trim(),
          current_amount: goalCurrent.trim(),
          target_date: goalDate || null,
          status: goalStatus,
        });
        setSuccess("Goal updated.");
      } else {
        await createGoal(token, {
          title: goalTitle.trim(),
          target_amount: goalTarget.trim(),
          current_amount: goalCurrent.trim(),
          currency: goalCurrency.trim().toUpperCase() || "INR",
          target_date: goalDate || null,
          status: goalStatus,
        });
        setSuccess("Goal created.");
      }
      setShowGoalForm(false);
      setEditingGoalId(null);
      setGoalTitle("");
      setGoalTarget("");
      await loadAll(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save goal.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteGoal = (g: GoalRecord) => {
    Alert.alert("Delete goal", `Delete "${g.title}"?`, [
      { text: "Cancel", style: "cancel" },
      {
        text: "Delete",
        style: "destructive",
        onPress: () => {
          void (async () => {
            setSubmitting(true);
            try {
              await deleteGoal(token, g.id);
              setSuccess("Goal deleted.");
              await loadAll(true);
            } catch (err) {
              setError(err instanceof Error ? err.message : "Delete failed.");
            } finally {
              setSubmitting(false);
            }
          })();
        },
      },
    ]);
  };

  const handleCreateCategory = async () => {
    if (submitting || !catName.trim()) return;
    setSubmitting(true);
    setError(null);
    setSuccess(null);
    try {
      await createCategory(token, { name: catName.trim(), kind: catKind });
      setCatName("");
      setSuccess("Category created.");
      await loadAll(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create category.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRenameCategory = async (id: string) => {
    if (submitting || !editCatName.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      await updateCategory(token, id, { name: editCatName.trim() });
      setEditingCatId(null);
      setSuccess("Category renamed.");
      await loadAll(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not rename category.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteCategory = (c: CategoryRecord) => {
    Alert.alert("Delete category", `Delete "${c.name}"?`, [
      { text: "Cancel", style: "cancel" },
      {
        text: "Delete",
        style: "destructive",
        onPress: () => {
          void (async () => {
            setSubmitting(true);
            try {
              await deleteCategory(token, c.id);
              setSuccess("Category deleted.");
              await loadAll(true);
            } catch (err) {
              setError(err instanceof Error ? err.message : "Delete failed.");
            } finally {
              setSubmitting(false);
            }
          })();
        },
      },
    ]);
  };

  const maxMonthly = dashboard
    ? Math.max(
        1,
        ...dashboard.monthly_summary.flatMap((m) => [Number(m.income) || 0, Number(m.expense) || 0]),
      )
    : 1;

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
            description="Track balances, transactions, budgets, goals, and scanned bills."
            title="Personal Finance"
          />

          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.tabsRow}>
            {(["overview", "transactions", "budgets", "goals", "categories"] as const).map((tab) => (
              <Pressable
                key={tab}
                onPress={() => setActiveTab(tab)}
                style={[styles.tabChip, activeTab === tab && styles.tabChipActive]}
              >
                <Text style={styles.tabText}>{tab}</Text>
              </Pressable>
            ))}
          </ScrollView>

          {error ? <Text style={styles.errorText}>{error}</Text> : null}
          {success ? <Text style={styles.successText}>{success}</Text> : null}

          {loading && !dashboard ? (
            <LoadingIndicator label="Loading personal finance..." />
          ) : (
            <>
              {/* OVERVIEW */}
              {activeTab === "overview" && dashboard && (
                <View style={styles.section}>
                  {alerts.length > 0 ? (
                    <Card>
                      <View style={styles.betweenRow}>
                        <View style={styles.rowGap}>
                          <AlertTriangle color={colors.warning} size={16} />
                          <Text style={styles.itemTitle}>
                            Budget & Savings Alerts ({alerts.length})
                          </Text>
                        </View>
                        <Button
                          onPress={() => setActiveTab("budgets")}
                          size="sm"
                          variant="ghost"
                        >
                          Budgets
                        </Button>
                      </View>
                      <View style={styles.section}>
                        {alerts.map((alert) => (
                          <View
                            key={alert.id}
                            style={{
                              padding: spacing.sm,
                              borderRadius: radius.md,
                              borderWidth: 1,
                              borderColor:
                                alert.severity === "critical"
                                  ? "rgba(239, 68, 68, 0.4)"
                                  : "rgba(245, 158, 11, 0.4)",
                              backgroundColor:
                                alert.severity === "critical"
                                  ? "rgba(239, 68, 68, 0.08)"
                                  : "rgba(245, 158, 11, 0.08)",
                              gap: spacing.xs,
                            }}
                          >
                            <View style={styles.betweenRow}>
                              <Text style={styles.itemTitle}>{alert.category_name}</Text>
                              <Badge variant={alert.severity === "critical" ? "error" : "warning"}>
                                {alert.alert_type === "savings_shortfall"
                                  ? "Savings Shortfall"
                                  : alert.alert_type === "budget_exceeded"
                                    ? "Exceeded"
                                    : "Near Limit"}
                              </Badge>
                            </View>
                            <Text style={styles.mutedText}>{alert.message}</Text>
                          </View>
                        ))}
                      </View>
                    </Card>
                  ) : null}
                  <View style={styles.rowGap}>
                    <Input
                      label="From (YYYY-MM-DD)"
                      onChangeText={(v) => handleDateFilterChange(v, setDashFromInput, setDashFrom)}
                      placeholder="YYYY-MM-DD"
                      value={dashFromInput}
                    />
                    <Input
                      label="To (YYYY-MM-DD)"
                      onChangeText={(v) => handleDateFilterChange(v, setDashToInput, setDashTo)}
                      placeholder="YYYY-MM-DD"
                      value={dashToInput}
                    />
                    {(dashFromInput || dashToInput) ? (
                      <Button
                        onPress={() => {
                          setDashFromInput("");
                          setDashToInput("");
                          setDashFrom("");
                          setDashTo("");
                        }}
                        size="sm"
                        variant="ghost"
                      >
                        Clear Dates
                      </Button>
                    ) : null}
                  </View>

                  <View style={styles.metricsGrid}>
                    <Card style={styles.metricCard}>
                      <Text style={styles.mutedText}>Balance ({dashboard.currency})</Text>
                      <Text style={styles.metricValue}>
                        {formatMoney(dashboard.current_balance, dashboard.currency)}
                      </Text>
                    </Card>
                    <Card style={styles.metricCard}>
                      <Text style={styles.mutedText}>Income</Text>
                      <Text style={[styles.metricValue, { color: colors.success }]}>
                        {formatMoney(dashboard.total_income, dashboard.currency)}
                      </Text>
                    </Card>
                    <Card style={styles.metricCard}>
                      <Text style={styles.mutedText}>Expenses</Text>
                      <Text style={[styles.metricValue, { color: colors.error }]}>
                        {formatMoney(dashboard.total_expenses, dashboard.currency)}
                      </Text>
                    </Card>
                  </View>

                  <Card title="Monthly Income vs. Expenses">
                    {dashboard.monthly_summary.length === 0 ? (
                      <Text style={styles.mutedText}>No monthly data yet.</Text>
                    ) : (
                      <View style={styles.section}>
                        {dashboard.monthly_summary.map((m) => (
                          <View key={m.month} style={{ gap: 4 }}>
                            <Text style={styles.itemTitle}>
                              {m.month} · Net {formatMoney(m.net, dashboard.currency)}
                            </Text>
                            <View style={styles.barTrack}>
                              <View
                                style={[
                                  styles.barFill,
                                  {
                                    backgroundColor: colors.success,
                                    width: `${Math.min(100, Math.round(((Number(m.income) || 0) / maxMonthly) * 100))}%`,
                                  },
                                ]}
                              />
                            </View>
                            <View style={styles.barTrack}>
                              <View
                                style={[
                                  styles.barFill,
                                  {
                                    backgroundColor: colors.error,
                                    width: `${Math.min(100, Math.round(((Number(m.expense) || 0) / maxMonthly) * 100))}%`,
                                  },
                                ]}
                              />
                            </View>
                          </View>
                        ))}
                      </View>
                    )}
                  </Card>

                  <Card title="Expense Breakdown">
                    {dashboard.category_breakdown.length === 0 ? (
                      <Text style={styles.mutedText}>No expenses recorded yet.</Text>
                    ) : (
                      <View style={styles.section}>
                        {dashboard.category_breakdown.map((c) => (
                          <View key={c.category_name} style={{ gap: 4 }}>
                            <View style={styles.betweenRow}>
                              <Text style={styles.itemTitle}>{c.category_name}</Text>
                              <Text style={styles.mutedText}>
                                {formatMoney(c.amount, dashboard.currency)} ({c.percentage}%)
                              </Text>
                            </View>
                            <View style={styles.barTrack}>
                              <View
                                style={[
                                  styles.barFill,
                                  {
                                    backgroundColor: colors.primary,
                                    width: `${Math.min(100, Number(c.percentage) || 0)}%`,
                                  },
                                ]}
                              />
                            </View>
                          </View>
                        ))}
                      </View>
                    )}
                  </Card>

                  <Card title="Recent Transactions">
                    {dashboard.recent_transactions.length === 0 ? (
                      <EmptyState
                        description="Add a transaction or scan a bill to get started."
                        icon={<Wallet color={colors.primary} size={24} />}
                        title="No transactions yet"
                      />
                    ) : (
                      <View style={styles.section}>
                        {dashboard.recent_transactions.map((tx) => (
                          <View key={tx.id} style={styles.listItemBox}>
                            <View style={{ flex: 1 }}>
                              <Text style={styles.itemTitle}>{tx.category_name}</Text>
                              <Text style={styles.mutedText}>
                                {new Date(tx.occurred_at).toLocaleDateString()}
                              </Text>
                            </View>
                            <Text
                              style={[
                                styles.itemTitle,
                                { color: tx.type === "income" ? colors.success : colors.error },
                              ]}
                            >
                              {tx.type === "income" ? "+" : "-"}
                              {formatMoney(tx.amount, tx.currency)}
                            </Text>
                          </View>
                        ))}
                      </View>
                    )}
                  </Card>
                </View>
              )}

              {/* TRANSACTIONS */}
              {activeTab === "transactions" && (
                <View style={styles.section}>
                  <View style={styles.rowWrap}>
                    <Button
                      leadingIcon={<Plus color={colors.background} size={14} />}
                      onPress={() => {
                        setEditingTxId(null);
                        setShowTxForm((p) => !p);
                      }}
                      size="sm"
                    >
                      {showTxForm ? "Close" : "Add"}
                    </Button>
                    <Button
                      leadingIcon={<Camera color={colors.text} size={14} />}
                      onPress={() => setShowScanner((p) => !p)}
                      size="sm"
                      variant="secondary"
                    >
                      Scan Bill
                    </Button>
                    <Button
                      leadingIcon={<FileSpreadsheet color={colors.text} size={14} />}
                      onPress={() => setShowCsvImport((p) => !p)}
                      size="sm"
                      variant="secondary"
                    >
                      Import Statement
                    </Button>
                  </View>

                  {showCsvImport && (
                    <CsvImportPanel
                      onClose={() => setShowCsvImport(false)}
                      onImported={() => {
                        setSuccess("CSV statement imported.");
                        void loadAll(true);
                      }}
                      token={token}
                    />
                  )}

                  {showScanner && (
                    <BillScannerPanel
                      onApplyExtracted={handleApplyScannedBill}
                      onClose={() => setShowScanner(false)}
                      token={token}
                    />
                  )}

                  {showTxForm && (
                    <Card title={editingTxId ? "Edit Transaction" : "New Transaction"}>
                      <View style={styles.section}>
                        <View style={styles.rowWrap}>
                          <Button
                            onPress={() => {
                              setTxType("expense");
                              setTxCategoryId("");
                            }}
                            size="sm"
                            variant={txType === "expense" ? "primary" : "secondary"}
                          >
                            Expense
                          </Button>
                          <Button
                            onPress={() => {
                              setTxType("income");
                              setTxCategoryId("");
                            }}
                            size="sm"
                            variant={txType === "income" ? "primary" : "secondary"}
                          >
                            Income
                          </Button>
                        </View>
                        <Input label="Amount" onChangeText={setTxAmount} placeholder="0.00" value={txAmount} />
                        <Input label="Currency" onChangeText={setTxCurrency} value={txCurrency} />
                        <Input label="Date (YYYY-MM-DD)" onChangeText={setTxDate} value={txDate} />
                        <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                          {categories
                            .filter((c) => c.kind === txType)
                            .map((c) => (
                              <Pressable
                                key={c.id}
                                onPress={() => {
                                  setTxCategoryId(c.id);
                                  setTxCategoryName(c.name);
                                }}
                                style={[
                                  styles.tabChip,
                                  txCategoryId === c.id && styles.tabChipActive,
                                ]}
                              >
                                <Text style={styles.tabText}>{c.name}</Text>
                              </Pressable>
                            ))}
                        </ScrollView>
                        {!txCategoryId && (
                          <Input
                            label="Category name"
                            onChangeText={setTxCategoryName}
                            placeholder="e.g. Food, Salary"
                            value={txCategoryName}
                          />
                        )}
                        <Input
                          label="Description (optional)"
                          onChangeText={setTxDescription}
                          value={txDescription}
                        />
                        <Button disabled={submitting} onPress={() => void handleSaveTransaction()} size="sm">
                          {editingTxId ? "Save Changes" : "Create Transaction"}
                        </Button>
                      </View>
                    </Card>
                  )}

                  <Card title="Filters">
                    <View style={styles.section}>
                      <View style={styles.rowWrap}>
                        {(["all", "income", "expense"] as const).map((t) => (
                          <Button
                            key={t}
                            onPress={() => {
                              setTxTypeFilter(t);
                              setTxOffset(0);
                            }}
                            size="sm"
                            variant={txTypeFilter === t ? "primary" : "secondary"}
                          >
                            {t}
                          </Button>
                        ))}
                      </View>
                      <Input
                        label="Category or description"
                        onChangeText={setTxCatInput}
                        placeholder="Search by category or description"
                        value={txCatInput}
                      />
                      <Input
                        label="From (YYYY-MM-DD)"
                        onChangeText={(v) =>
                          handleDateFilterChange(v, setTxDateFromInput, setTxDateFrom, true)
                        }
                        placeholder="YYYY-MM-DD"
                        value={txDateFromInput}
                      />
                      <Input
                        label="To (YYYY-MM-DD)"
                        onChangeText={(v) =>
                          handleDateFilterChange(v, setTxDateToInput, setTxDateTo, true)
                        }
                        placeholder="YYYY-MM-DD"
                        value={txDateToInput}
                      />
                    </View>
                  </Card>

                  {transactions.length === 0 ? (
                    <EmptyState
                      description="No transactions match your filters."
                      icon={<Receipt color={colors.primary} size={28} />}
                      title="No transactions"
                    />
                  ) : (
                    <View style={styles.section}>
                      {transactions.map((tx) => (
                        <Card key={tx.id}>
                          <View style={styles.betweenRow}>
                            <View style={{ flex: 1 }}>
                              <Text style={styles.itemTitle}>{tx.category_name}</Text>
                              <Text style={styles.mutedText}>
                                {new Date(tx.occurred_at).toLocaleDateString()}
                                {tx.description ? ` · ${tx.description}` : ""}
                              </Text>
                            </View>
                            <Text
                              style={[
                                styles.itemTitle,
                                { color: tx.type === "income" ? colors.success : colors.error },
                              ]}
                            >
                              {tx.type === "income" ? "+" : "-"}
                              {formatMoney(tx.amount, tx.currency)}
                            </Text>
                          </View>
                          <View style={[styles.rowWrap, { marginTop: spacing.xs }]}>
                            <Button
                              leadingIcon={<Edit3 color={colors.text} size={14} />}
                              onPress={() => {
                                setEditingTxId(tx.id);
                                setTxType(tx.type);
                                setTxAmount(tx.amount);
                                setTxCurrency(tx.currency);
                                setTxCategoryId(tx.category_id || "");
                                setTxCategoryName(tx.category_name);
                                setTxDescription(tx.description || "");
                                setTxDate(tx.occurred_at.slice(0, 10));
                                setShowTxForm(true);
                              }}
                              size="sm"
                              variant="secondary"
                            >
                              Edit
                            </Button>
                            <Button
                              leadingIcon={<Trash2 color={colors.secondary} size={14} />}
                              onPress={() => handleDeleteTransaction(tx)}
                              size="sm"
                              variant="outline"
                            >
                              Delete
                            </Button>
                          </View>
                        </Card>
                      ))}
                      <View style={styles.betweenRow}>
                        <Button
                          disabled={txOffset === 0}
                          onPress={() => setTxOffset((p) => Math.max(0, p - PAGE_SIZE))}
                          size="sm"
                          variant="secondary"
                        >
                          Previous
                        </Button>
                        <Text style={styles.mutedText}>
                          {txOffset + 1}–{Math.min(txOffset + transactions.length, txTotal)} / {txTotal}
                        </Text>
                        <Button
                          disabled={txOffset + PAGE_SIZE >= txTotal}
                          onPress={() => setTxOffset((p) => p + PAGE_SIZE)}
                          size="sm"
                          variant="secondary"
                        >
                          Next
                        </Button>
                      </View>
                    </View>
                  )}
                </View>
              )}

              {/* BUDGETS */}
              {activeTab === "budgets" && (
                <View style={styles.section}>
                  <Button
                    leadingIcon={<Plus color={colors.background} size={14} />}
                    onPress={() => {
                      setEditingBudget(null);
                      setShowBudgetForm((p) => !p);
                    }}
                    size="sm"
                  >
                    {showBudgetForm ? "Close" : "New Budget"}
                  </Button>

                  {showBudgetForm && (
                    <Card title={editingBudget ? "Edit Budget Metadata" : "Create Budget"}>
                      <View style={styles.section}>
                        {editingBudget && (
                          <Text style={{ color: colors.warning, fontSize: typography.caption.fontSize }}>
                            Note: PATCH updates metadata only; existing allocations are preserved.
                          </Text>
                        )}
                        <Input label="Name" onChangeText={setBudgetName} value={budgetName} />
                        <Input label="Total Amount" onChangeText={setBudgetTotal} value={budgetTotal} />
                        {!editingBudget && (
                          <Input label="Currency" onChangeText={setBudgetCurrency} value={budgetCurrency} />
                        )}
                        <Input label="Period Start (YYYY-MM-DD)" onChangeText={setBudgetStart} value={budgetStart} />
                        <Input label="Period End (YYYY-MM-DD)" onChangeText={setBudgetEnd} value={budgetEnd} />
                        {!editingBudget && (
                          <View style={styles.section}>
                            <Text style={styles.itemTitle}>Allocations (≤ 100%)</Text>
                            {allocations.map((a, idx) => (
                              <View key={idx} style={styles.rowWrap}>
                                <View style={{ flex: 1 }}>
                                  <Input
                                    label="Category"
                                    onChangeText={(v) =>
                                      setAllocations((prev) =>
                                        prev.map((x, i) => (i === idx ? { ...x, category_name: v } : x)),
                                      )
                                    }
                                    value={a.category_name}
                                  />
                                </View>
                                <View style={{ width: 90 }}>
                                  <Input
                                    label="%"
                                    onChangeText={(v) =>
                                      setAllocations((prev) =>
                                        prev.map((x, i) => (i === idx ? { ...x, percentage: v } : x)),
                                      )
                                    }
                                    value={a.percentage}
                                  />
                                </View>
                              </View>
                            ))}
                            <Button
                              onPress={() =>
                                setAllocations((p) => [...p, { category_name: "", percentage: "0" }])
                              }
                              size="sm"
                              variant="outline"
                            >
                              Add Allocation
                            </Button>
                          </View>
                        )}
                        <Button disabled={submitting} onPress={() => void handleSaveBudget()} size="sm">
                          {editingBudget ? "Save Metadata" : "Create Budget"}
                        </Button>
                      </View>
                    </Card>
                  )}

                  {budgets.length === 0 ? (
                    <EmptyState
                      description="Create a budget to track spending limits."
                      icon={<PieChart color={colors.primary} size={28} />}
                      title="No budgets"
                    />
                  ) : (
                    budgets.map((b) => (
                      <Card key={b.id}>
                        <View style={styles.betweenRow}>
                          <Text style={styles.itemTitle}>{b.name}</Text>
                          <Badge variant={b.is_active ? "success" : "neutral"}>
                            {b.is_active ? "Active" : "Inactive"}
                          </Badge>
                        </View>
                        <Text style={styles.mutedText}>
                          Spent {formatMoney(b.spent_amount, b.currency)} /{" "}
                          {formatMoney(b.total_amount, b.currency)} ({b.percentage_used}%)
                        </Text>
                        <View style={styles.barTrack}>
                          <View
                            style={[
                              styles.barFill,
                              {
                                backgroundColor:
                                  Number(b.remaining_amount) < 0 ? colors.error : colors.primary,
                                width: `${Math.min(100, Number(b.percentage_used) || 0)}%`,
                              },
                            ]}
                          />
                        </View>
                        {b.allocations.map((a, i) => (
                          <Text key={a.id || `${b.id}-${i}`} style={styles.mutedText}>
                            · {a.category_name}: {formatMoney(a.spent_amount, b.currency)} /{" "}
                            {formatMoney(a.allocated_amount, b.currency)} ({a.percentage_used}%)
                          </Text>
                        ))}
                        <View style={[styles.rowWrap, { marginTop: spacing.xs }]}>
                          <Button
                            onPress={() => {
                              setEditingBudget(b);
                              setBudgetName(b.name);
                              setBudgetTotal(b.total_amount);
                              setBudgetStart(b.period_start || "");
                              setBudgetEnd(b.period_end || "");
                              setShowBudgetForm(true);
                            }}
                            size="sm"
                            variant="secondary"
                          >
                            Edit
                          </Button>
                          <Button onPress={() => handleDeleteBudget(b)} size="sm" variant="outline">
                            Delete
                          </Button>
                        </View>
                      </Card>
                    ))
                  )}
                </View>
              )}

              {/* GOALS */}
              {activeTab === "goals" && (
                <View style={styles.section}>
                  <Button
                    leadingIcon={<Plus color={colors.background} size={14} />}
                    onPress={() => {
                      setEditingGoalId(null);
                      setShowGoalForm((p) => !p);
                    }}
                    size="sm"
                  >
                    {showGoalForm ? "Close" : "New Goal"}
                  </Button>

                  {showGoalForm && (
                    <Card title={editingGoalId ? "Edit Goal" : "Create Goal"}>
                      <View style={styles.section}>
                        <Input label="Title" onChangeText={setGoalTitle} value={goalTitle} />
                        <Input label="Target Amount" onChangeText={setGoalTarget} value={goalTarget} />
                        <Input label="Current Amount" onChangeText={setGoalCurrent} value={goalCurrent} />
                        {!editingGoalId && (
                          <Input label="Currency" onChangeText={setGoalCurrency} value={goalCurrency} />
                        )}
                        <Input label="Target Date (YYYY-MM-DD)" onChangeText={setGoalDate} value={goalDate} />
                        <View style={styles.rowWrap}>
                          {(["active", "completed", "archived"] as const).map((st) => (
                            <Button
                              key={st}
                              onPress={() => setGoalStatus(st)}
                              size="sm"
                              variant={goalStatus === st ? "primary" : "secondary"}
                            >
                              {st}
                            </Button>
                          ))}
                        </View>
                        <Button disabled={submitting} onPress={() => void handleSaveGoal()} size="sm">
                          {editingGoalId ? "Save Goal" : "Create Goal"}
                        </Button>
                      </View>
                    </Card>
                  )}

                  {goals.length === 0 ? (
                    <EmptyState
                      description="Add a financial goal to track your savings progress."
                      icon={<Target color={colors.primary} size={28} />}
                      title="No goals"
                    />
                  ) : (
                    goals.map((g) => (
                      <Card key={g.id}>
                        <View style={styles.betweenRow}>
                          <Text style={styles.itemTitle}>{g.title}</Text>
                          <Badge variant={g.status === "completed" ? "success" : "info"}>
                            {g.status}
                          </Badge>
                        </View>
                        <Text style={styles.mutedText}>
                          {formatMoney(g.current_amount, g.currency)} /{" "}
                          {formatMoney(g.target_amount, g.currency)} ({g.progress_percentage}%)
                          {g.target_date ? ` · ${g.target_date}` : ""}
                        </Text>
                        <View style={styles.barTrack}>
                          <View
                            style={[
                              styles.barFill,
                              {
                                backgroundColor: colors.primary,
                                width: `${Math.min(100, Number(g.progress_percentage) || 0)}%`,
                              },
                            ]}
                          />
                        </View>
                        <View style={[styles.rowWrap, { marginTop: spacing.xs }]}>
                          <Button
                            onPress={() => {
                              setEditingGoalId(g.id);
                              setGoalTitle(g.title);
                              setGoalTarget(g.target_amount);
                              setGoalCurrent(g.current_amount);
                              setGoalDate(g.target_date || "");
                              setGoalStatus(g.status);
                              setShowGoalForm(true);
                            }}
                            size="sm"
                            variant="secondary"
                          >
                            Edit
                          </Button>
                          <Button onPress={() => handleDeleteGoal(g)} size="sm" variant="outline">
                            Delete
                          </Button>
                        </View>
                      </Card>
                    ))
                  )}
                </View>
              )}

              {/* CATEGORIES */}
              {activeTab === "categories" && (
                <View style={styles.section}>
                  <Card title="Create Category">
                    <View style={styles.section}>
                      <Input label="Name" onChangeText={setCatName} value={catName} />
                      <View style={styles.rowWrap}>
                        <Button
                          onPress={() => setCatKind("expense")}
                          size="sm"
                          variant={catKind === "expense" ? "primary" : "secondary"}
                        >
                          Expense
                        </Button>
                        <Button
                          onPress={() => setCatKind("income")}
                          size="sm"
                          variant={catKind === "income" ? "primary" : "secondary"}
                        >
                          Income
                        </Button>
                      </View>
                      <Button disabled={submitting} onPress={() => void handleCreateCategory()} size="sm">
                        Add Category
                      </Button>
                    </View>
                  </Card>

                  {categories.length === 0 ? (
                    <EmptyState
                      description="No categories available."
                      icon={<Tag color={colors.primary} size={24} />}
                      title="No categories"
                    />
                  ) : (
                    categories.map((c) => (
                      <Card key={c.id}>
                        {editingCatId === c.id ? (
                          <View style={styles.section}>
                            <Input label="Rename" onChangeText={setEditCatName} value={editCatName} />
                            <View style={styles.rowWrap}>
                              <Button onPress={() => void handleRenameCategory(c.id)} size="sm">
                                Save
                              </Button>
                              <Button onPress={() => setEditingCatId(null)} size="sm" variant="ghost">
                                Cancel
                              </Button>
                            </View>
                          </View>
                        ) : (
                          <View style={styles.betweenRow}>
                            <View style={styles.rowWrap}>
                              {c.is_system ? <Lock color={colors.muted} size={14} /> : null}
                              <Text style={styles.itemTitle}>{c.name}</Text>
                              <Badge variant="neutral">{c.kind}</Badge>
                              {c.is_system ? <Badge variant="neutral">System</Badge> : null}
                            </View>
                            {!c.is_system && (
                              <View style={styles.rowWrap}>
                                <Button
                                  onPress={() => {
                                    setEditingCatId(c.id);
                                    setEditCatName(c.name);
                                  }}
                                  size="sm"
                                  variant="secondary"
                                >
                                  Rename
                                </Button>
                                <Button
                                  onPress={() => handleDeleteCategory(c)}
                                  size="sm"
                                  variant="outline"
                                >
                                  Delete
                                </Button>
                              </View>
                            )}
                          </View>
                        )}
                      </Card>
                    ))
                  )}
                </View>
              )}
            </>
          )}
        </ScrollView>
      </PageContainer>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  scrollContent: {
    gap: spacing.md,
    paddingBottom: 112,
  },
  tabsRow: {
    flexDirection: "row",
  },
  tabChip: {
    backgroundColor: colors.elevated,
    borderColor: colors.border,
    borderRadius: radius.md,
    borderWidth: 1,
    marginRight: spacing.xs,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs,
  },
  tabChipActive: {
    borderColor: colors.primary,
  },
  tabText: {
    color: colors.text,
    fontSize: typography.caption.fontSize,
    textTransform: "capitalize",
  },
  section: {
    gap: spacing.sm,
  },
  rowGap: {
    gap: spacing.sm,
  },
  rowWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.xs,
  },
  betweenRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: spacing.sm,
  },
  metricsGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: spacing.sm,
  },
  metricCard: {
    flexGrow: 1,
    minWidth: 140,
  },
  metricValue: {
    color: colors.text,
    fontSize: typography.heading2.fontSize,
    fontWeight: "700",
    marginTop: spacing.xs,
  },
  itemTitle: {
    color: colors.text,
    fontSize: typography.body.fontSize,
    fontWeight: "600",
  },
  mutedText: {
    color: colors.muted,
    fontSize: typography.caption.fontSize,
  },
  barTrack: {
    height: 8,
    backgroundColor: colors.elevated,
    borderRadius: radius.sm,
    overflow: "hidden",
  },
  barFill: {
    height: "100%",
  },
  listItemBox: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    backgroundColor: colors.elevated,
    borderRadius: radius.md,
    padding: spacing.sm,
  },
  errorText: {
    color: colors.error,
    fontSize: typography.body.fontSize,
  },
  successText: {
    color: colors.success,
    fontSize: typography.body.fontSize,
  },
});
