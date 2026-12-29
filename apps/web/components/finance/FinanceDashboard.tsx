"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, ArrowDownRight, ArrowUpRight, BarChart3, RefreshCw, Wallet } from "lucide-react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, Card, EmptyState, Input, LoadingIndicator } from "../ui";
import {
  financeRequestJson,
  formatMoney,
  type FinanceAlertRecord,
  type FinanceAlertsResponse,
  type FinanceDashboardResponse,
} from "../../lib/finance/types";

interface FinanceDashboardProps {
  refreshToken: number;
  onNavigateTab: (tab: "transactions" | "budgets" | "goals" | "categories") => void;
}

export function FinanceDashboard({ refreshToken, onNavigateTab }: FinanceDashboardProps) {
  const [data, setData] = useState<FinanceDashboardResponse | null>(null);
  const [alerts, setAlerts] = useState<FinanceAlertRecord[]>([]);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ recent_limit: "5" });
      if (dateFrom) params.set("date_from", `${dateFrom}T00:00:00Z`);
      if (dateTo) params.set("date_to", `${dateTo}T23:59:59Z`);
      const [res, alertsRes] = await Promise.all([
        financeRequestJson<FinanceDashboardResponse>(
          `/api/finance/dashboard?${params.toString()}`,
        ),
        financeRequestJson<FinanceAlertsResponse>("/api/finance/alerts").catch(() => ({
          items: [],
        })),
      ]);
      setData(res);
      setAlerts(alertsRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load finance dashboard.");
    } finally {
      setLoading(false);
    }
  }, [dateFrom, dateTo]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard, refreshToken]);

  const maxMonthlyValue = data
    ? Math.max(
        1,
        ...data.monthly_summary.flatMap((m) => [Number(m.income) || 0, Number(m.expense) || 0]),
      )
    : 1;

  return (
    <div style={{ display: "grid", gap: spacing.lg }}>
      {/* Date range filter */}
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
          <div style={{ display: "flex", flexWrap: "wrap", gap: spacing.sm, alignItems: "flex-end" }}>
            <div style={{ minWidth: 170 }}>
              <Input
                label="From date"
                onChange={(e) => setDateFrom(e.target.value)}
                type="text"
                placeholder="YYYY-MM-DD"
                value={dateFrom}
              />
            </div>
            <div style={{ minWidth: 170 }}>
              <Input
                label="To date"
                onChange={(e) => setDateTo(e.target.value)}
                type="text"
                placeholder="YYYY-MM-DD"
                value={dateTo}
              />
            </div>
            {(dateFrom || dateTo) && (
              <Button
                onPress={() => {
                  setDateFrom("");
                  setDateTo("");
                }}
                size="sm"
                variant="ghost"
              >
                Clear dates
              </Button>
            )}
          </div>
          <Button
            leadingIcon={<RefreshCw size={14} />}
            onPress={() => void loadDashboard()}
            size="sm"
            variant="secondary"
          >
            Refresh
          </Button>
        </div>
        {data && (
          <div style={{ marginTop: spacing.xs, fontSize: typography.caption.fontSize, color: colors.muted }}>
            Totals are scoped to the backend-selected currency ({data.currency}).
          </div>
        )}
      </Card>

      {error && (
        <Card>
          <div style={{ color: colors.error, fontSize: typography.body.fontSize }}>{error}</div>
        </Card>
      )}

      {alerts.length > 0 && (
        <Card>
          <div style={{ display: "grid", gap: spacing.sm }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: spacing.sm }}>
              <div style={{ display: "flex", alignItems: "center", gap: spacing.xs }}>
                <AlertTriangle size={16} color={colors.warning} />
                <span style={{ fontWeight: 600, color: colors.text }}>
                  Budget &amp; Savings Alerts ({alerts.length})
                </span>
              </div>
              <Button onPress={() => onNavigateTab("budgets")} size="sm" variant="ghost">
                Review Budgets
              </Button>
            </div>
            {alerts.map((alert) => (
              <div
                key={alert.id}
                style={{
                  padding: spacing.sm,
                  borderRadius: radius.md,
                  border: `1px solid ${
                    alert.severity === "critical"
                      ? "rgba(239, 68, 68, 0.4)"
                      : "rgba(245, 158, 11, 0.4)"
                  }`,
                  backgroundColor:
                    alert.severity === "critical"
                      ? "rgba(239, 68, 68, 0.08)"
                      : "rgba(245, 158, 11, 0.08)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: spacing.sm,
                  flexWrap: "wrap",
                }}
              >
                <span style={{ fontSize: typography.body.fontSize, color: colors.text }}>
                  {alert.message}
                </span>
                <Badge variant={alert.severity === "critical" ? "error" : "warning"}>
                  {alert.alert_type === "savings_shortfall"
                    ? "Savings Shortfall"
                    : alert.alert_type === "budget_exceeded"
                      ? "Exceeded"
                      : "Near Limit"}
                </Badge>
              </div>
            ))}
          </div>
        </Card>
      )}

      {loading ? (
        <Card>
          <LoadingIndicator label="Loading finance overview..." />
        </Card>
      ) : !data ? (
        <EmptyState
          description="Add your first income or expense transaction to see your balance and analytics."
          icon={<Wallet color={colors.primary} size={28} />}
          title="No financial data yet"
        />
      ) : (
        <>
          {/* Asymmetric Bento KPI Overview */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="glass-highlight rounded-2xl p-6 lg:col-span-6">
              <div style={{ fontSize: typography.caption.fontSize, color: colors.secondary }}>
                Net Balance · {data.currency}
              </div>
              <div
                style={{
                  marginTop: spacing.sm,
                  fontSize: "2.25rem",
                  fontWeight: 800,
                  letterSpacing: "-0.02em",
                  color: Number(data.current_balance) >= 0 ? colors.text : colors.error,
                }}
              >
                {formatMoney(data.current_balance, data.currency)}
              </div>
              <div style={{ marginTop: spacing.xs, fontSize: typography.caption.fontSize, color: colors.muted }}>
                Computed from {data.currency}-scoped transactions
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:col-span-6">
              <Card variant="elevated">
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 6,
                    fontSize: typography.caption.fontSize,
                    color: colors.muted,
                  }}
                >
                  <ArrowUpRight color={colors.success} size={14} /> Total Income
                </div>
                <div
                  style={{
                    marginTop: spacing.xs,
                    fontSize: "1.5rem",
                    fontWeight: 700,
                    color: colors.success,
                  }}
                >
                  {formatMoney(data.total_income, data.currency)}
                </div>
              </Card>
              <Card variant="elevated">
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 6,
                    fontSize: typography.caption.fontSize,
                    color: colors.muted,
                  }}
                >
                  <ArrowDownRight color={colors.error} size={14} /> Total Expenses
                </div>
                <div
                  style={{
                    marginTop: spacing.xs,
                    fontSize: "1.5rem",
                    fontWeight: 700,
                    color: colors.error,
                  }}
                >
                  {formatMoney(data.total_expenses, data.currency)}
                </div>
              </Card>
            </div>
          </div>

          {/* Monthly Chart + Category Breakdown */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
              gap: spacing.lg,
            }}
          >
            <Card title="Monthly Income vs. Expenses">
              {data.monthly_summary.length === 0 ? (
                <div style={{ color: colors.muted, fontSize: typography.body.fontSize }}>
                  No monthly transactions in the selected range.
                </div>
              ) : (
                <div style={{ display: "grid", gap: spacing.sm, marginTop: spacing.sm }}>
                  {data.monthly_summary.map((item) => {
                    const incPct = Math.round(((Number(item.income) || 0) / maxMonthlyValue) * 100);
                    const expPct = Math.round(((Number(item.expense) || 0) / maxMonthlyValue) * 100);
                    return (
                      <div key={item.month} style={{ display: "grid", gap: 4 }}>
                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            fontSize: typography.caption.fontSize,
                            color: colors.text,
                          }}
                        >
                          <span style={{ fontWeight: 600 }}>{item.month}</span>
                          <span style={{ color: colors.muted }}>
                            Net {formatMoney(item.net, data.currency)}
                          </span>
                        </div>
                        <div style={{ display: "grid", gap: 4 }}>
                          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                            <div
                              style={{
                                height: 8,
                                width: `${Math.max(incPct, Number(item.income) > 0 ? 4 : 0)}%`,
                                backgroundColor: colors.success,
                                borderRadius: radius.sm,
                              }}
                            />
                            <span style={{ fontSize: typography.caption.fontSize, color: colors.success }}>
                              {formatMoney(item.income, data.currency)}
                            </span>
                          </div>
                          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                            <div
                              style={{
                                height: 8,
                                width: `${Math.max(expPct, Number(item.expense) > 0 ? 4 : 0)}%`,
                                backgroundColor: colors.error,
                                borderRadius: radius.sm,
                              }}
                            />
                            <span style={{ fontSize: typography.caption.fontSize, color: colors.error }}>
                              {formatMoney(item.expense, data.currency)}
                            </span>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </Card>

            <Card title="Expense Breakdown by Category">
              {data.category_breakdown.length === 0 ? (
                <div style={{ color: colors.muted, fontSize: typography.body.fontSize }}>
                  No expense categories recorded yet.
                </div>
              ) : (
                <div style={{ display: "grid", gap: spacing.sm, marginTop: spacing.sm }}>
                  {data.category_breakdown.map((cat) => (
                    <div key={cat.category_name} style={{ display: "grid", gap: 4 }}>
                      <div
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          fontSize: typography.body.fontSize,
                        }}
                      >
                        <span style={{ color: colors.text }}>{cat.category_name}</span>
                        <span style={{ color: colors.muted }}>
                          {formatMoney(cat.amount, data.currency)} ({cat.percentage}%)
                        </span>
                      </div>
                      <div
                        style={{
                          height: 8,
                          backgroundColor: colors.elevated,
                          borderRadius: radius.sm,
                          overflow: "hidden",
                        }}
                      >
                        <div
                          style={{
                            height: "100%",
                            width: `${Math.min(100, Number(cat.percentage) || 0)}%`,
                            backgroundColor: colors.primary,
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          {/* Recent Transactions */}
          <Card title="Recent Transactions">
            {data.recent_transactions.length === 0 ? (
              <EmptyState
                action={{ label: "Add transaction", onPress: () => onNavigateTab("transactions") }}
                description="Record income or expenses to see your recent activity here."
                icon={<BarChart3 color={colors.primary} size={24} />}
                title="No recent transactions"
              />
            ) : (
              <div style={{ display: "grid", gap: spacing.xs, marginTop: spacing.sm }}>
                {data.recent_transactions.map((tx) => (
                  <div
                    key={tx.id}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: spacing.sm,
                      padding: spacing.sm,
                      borderRadius: radius.md,
                      backgroundColor: colors.elevated,
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 600, color: colors.text }}>
                        {tx.category_name}
                        {tx.description ? ` · ${tx.description}` : ""}
                      </div>
                      <div style={{ fontSize: typography.caption.fontSize, color: colors.muted }}>
                        {new Date(tx.occurred_at).toLocaleDateString()}
                      </div>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: spacing.sm }}>
                      <Badge variant={tx.type === "income" ? "success" : "error"}>{tx.type}</Badge>
                      <span
                        style={{
                          fontWeight: 600,
                          color: tx.type === "income" ? colors.success : colors.error,
                        }}
                      >
                        {tx.type === "income" ? "+" : "-"}
                        {formatMoney(tx.amount, tx.currency)}
                      </span>
                    </div>
                  </div>
                ))}
                <div style={{ marginTop: spacing.xs }}>
                  <Button
                    onPress={() => onNavigateTab("transactions")}
                    size="sm"
                    variant="outline"
                  >
                    View all transactions
                  </Button>
                </div>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
