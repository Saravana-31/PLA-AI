"use client";

import { useCallback, useEffect, useState } from "react";
import { spacing } from "@pla-ai/design-tokens";
import { Button, Card } from "../ui";
import {
  financeRequestJson,
  type CategoryListResponse,
  type CategoryRecord,
} from "../../lib/finance/types";
import { BudgetsPanel } from "./BudgetsPanel";
import { CategoriesPanel } from "./CategoriesPanel";
import { FinanceDashboard } from "./FinanceDashboard";
import { GoalsPanel } from "./GoalsPanel";
import { TransactionsPanel } from "./TransactionsPanel";

type FinanceTab = "dashboard" | "transactions" | "budgets" | "goals" | "categories";

const TABS: { id: FinanceTab; label: string }[] = [
  { id: "dashboard", label: "Dashboard" },
  { id: "transactions", label: "Transactions" },
  { id: "budgets", label: "Budgets" },
  { id: "goals", label: "Goals" },
  { id: "categories", label: "Categories" },
];

export function FinanceWorkspace() {
  const [activeTab, setActiveTab] = useState<FinanceTab>("dashboard");
  const [categories, setCategories] = useState<CategoryRecord[]>([]);
  const [categoriesLoading, setCategoriesLoading] = useState(true);
  const [refreshToken, setRefreshToken] = useState(0);

  const loadCategories = useCallback(async () => {
    setCategoriesLoading(true);
    try {
      const res = await financeRequestJson<CategoryListResponse>("/api/finance/categories");
      setCategories(res.items);
    } catch {
      // Panels handle individual errors cleanly
    } finally {
      setCategoriesLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadCategories();
  }, [loadCategories]);

  const handleDataChanged = useCallback(() => {
    setRefreshToken((prev) => prev + 1);
  }, []);

  const handleCategoriesChanged = useCallback(() => {
    void loadCategories();
    setRefreshToken((prev) => prev + 1);
  }, [loadCategories]);

  return (
    <div style={{ display: "grid", gap: spacing.lg }}>
      <Card>
        <div style={{ display: "flex", flexWrap: "wrap", gap: spacing.xs }}>
          {TABS.map((tab) => (
            <Button
              key={tab.id}
              onPress={() => setActiveTab(tab.id)}
              size="sm"
              variant={activeTab === tab.id ? "primary" : "secondary"}
            >
              {tab.label}
            </Button>
          ))}
        </div>
      </Card>

      {activeTab === "dashboard" && (
        <FinanceDashboard onNavigateTab={(tab) => setActiveTab(tab)} refreshToken={refreshToken} />
      )}
      {activeTab === "transactions" && (
        <TransactionsPanel categories={categories} onDataChanged={handleDataChanged} />
      )}
      {activeTab === "budgets" && (
        <BudgetsPanel
          categories={categories}
          onDataChanged={handleDataChanged}
          refreshToken={refreshToken}
        />
      )}
      {activeTab === "goals" && <GoalsPanel />}
      {activeTab === "categories" && (
        <CategoriesPanel
          categories={categories}
          loading={categoriesLoading}
          onChanged={handleCategoriesChanged}
        />
      )}
    </div>
  );
}
