"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, ArrowRight, ShieldCheck, Sparkles, Upload } from "lucide-react";
import { colors, radius, typography } from "@pla-ai/design-tokens";
import { Badge, Button, GlassPanel } from "../ui";
import type { FinanceAlertRecord, FinanceAlertsResponse } from "../../lib/finance/types";
import {
  AssistantIcon,
  DocumentsIcon,
  FinanceIcon,
  MemoryIcon,
  ProductivityIcon,
} from "../ui/ModuleIcons";

export function Dashboard() {
  const router = useRouter();
  const [alerts, setAlerts] = useState<FinanceAlertRecord[]>([]);

  useEffect(() => {
    let active = true;
    fetch("/api/finance/alerts", { cache: "no-store" })
      .then((res) => (res.ok ? (res.json() as Promise<FinanceAlertsResponse>) : { items: [] }))
      .then((data) => {
        if (active && Array.isArray(data.items)) {
          setAlerts(data.items);
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="pla-page-enter space-y-6">
      {alerts.length > 0 && (
        <GlassPanel className="p-4" variant="secondary">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-start gap-3">
              <AlertTriangle aria-hidden="true" className="mt-0.5 shrink-0" color={colors.warning} size={18} />
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold" style={{ color: colors.text }}>
                    Budget &amp; Savings Alerts ({alerts.length})
                  </span>
                  <Badge variant={alerts[0].severity === "critical" ? "error" : "warning"}>
                    {alerts[0].category_name}
                  </Badge>
                </div>
                <p className="text-xs" style={{ color: colors.muted }}>
                  {alerts[0].message}
                </p>
              </div>
            </div>
            <Button onPress={() => router.push("/finance")} size="sm" variant="secondary">
              Review in Finance
            </Button>
          </div>
        </GlassPanel>
      )}
      {/* Asymmetric 12-col Bento Hero */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Featured Hero + AI Assistant Spotlight (7 cols) */}
        <GlassPanel className="flex flex-col justify-between gap-6 p-7 sm:p-9 lg:col-span-7" variant="highlight">
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-3">
              <Badge showDot variant="info">
                PLA-AI Intelligence Workspace
              </Badge>
              <AssistantIcon active size={26} />
            </div>
            <h1
              style={{
                color: colors.text,
                fontSize: typography.hero.fontSize,
                fontWeight: typography.hero.fontWeight,
                lineHeight: 1.06,
                letterSpacing: "-0.03em",
              }}
            >
              One intelligent workspace.{" "}
              <span
                style={{
                  backgroundImage: `linear-gradient(135deg, ${colors.primaryBright} 0%, ${colors.accent} 100%)`,
                  WebkitBackgroundClip: "text",
                  WebkitTextFillColor: "transparent",
                }}
              >
                Infinite possibilities.
              </span>
            </h1>
            <p className="max-w-xl leading-relaxed" style={{ color: colors.muted, fontSize: "0.98rem" }}>
              Converse with your private documents, review verified personal memories, and manage
              your finances with precision—layered in one unified glass workspace.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <Button
              leadingIcon={<Sparkles aria-hidden="true" size={16} />}
              onPress={() => router.push("/assistant")}
              trailingIcon={<ArrowRight aria-hidden="true" size={16} />}
            >
              Launch AI Assistant
            </Button>
            <Button
              leadingIcon={<Upload aria-hidden="true" size={16} />}
              onPress={() => router.push("/documents")}
              variant="secondary"
            >
              Ingest Document
            </Button>
          </div>
        </GlassPanel>

        {/* Stacked Right Bento Column (5 cols) */}
        <div className="grid grid-cols-1 gap-5 lg:col-span-5">
          <button
            className="text-left focus-visible:outline focus-visible:outline-2"
            onClick={() => router.push("/finance")}
            style={{ outlineColor: colors.primary, borderRadius: radius.xl }}
            type="button"
          >
            <GlassPanel interactive variant="primary">
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-start gap-3.5">
                  <span
                    className="glass-secondary inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl"
                    style={{ color: colors.accent }}
                  >
                    <FinanceIcon active size={22} />
                  </span>
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <h2
                        style={{
                          color: colors.text,
                          fontSize: typography.heading3.fontSize,
                          fontWeight: typography.heading3.fontWeight,
                        }}
                      >
                        Personal Finance
                      </h2>
                      <Badge variant="success">Active</Badge>
                    </div>
                    <p style={{ color: colors.muted, fontSize: typography.body.fontSize }}>
                      Track balances, budgets, goals, and categories with Decimal precision.
                    </p>
                  </div>
                </div>
                <ArrowRight aria-hidden="true" color={colors.secondary} size={18} />
              </div>
            </GlassPanel>
          </button>

          <button
            className="text-left focus-visible:outline focus-visible:outline-2"
            onClick={() => router.push("/documents")}
            style={{ outlineColor: colors.primary, borderRadius: radius.xl }}
            type="button"
          >
            <GlassPanel interactive variant="secondary">
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-start gap-3.5">
                  <span
                    className="glass-secondary inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl"
                    style={{ color: colors.primaryBright }}
                  >
                    <DocumentsIcon active size={22} />
                  </span>
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <h2
                        style={{
                          color: colors.text,
                          fontSize: typography.heading3.fontSize,
                          fontWeight: typography.heading3.fontWeight,
                        }}
                      >
                        Document Intelligence
                      </h2>
                      <Badge variant="success">Active</Badge>
                    </div>
                    <p style={{ color: colors.muted, fontSize: typography.body.fontSize }}>
                      Private PDF & TXT ingestion with multilingual semantic & hybrid retrieval.
                    </p>
                  </div>
                </div>
                <ArrowRight aria-hidden="true" color={colors.secondary} size={18} />
              </div>
            </GlassPanel>
          </button>
        </div>
      </div>

      {/* Bottom Asymmetric Row: Memory (8 cols) + Productivity & Security (4 cols) */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <button
          className="text-left focus-visible:outline focus-visible:outline-2 lg:col-span-7"
          onClick={() => router.push("/memory")}
          style={{ outlineColor: colors.primary, borderRadius: radius.xl }}
          type="button"
        >
          <GlassPanel className="h-full" interactive variant="primary">
            <div className="flex h-full flex-col justify-between gap-4">
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-start gap-4">
                  <span
                    className="glass-secondary inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl"
                    style={{ color: colors.primaryBright }}
                  >
                    <MemoryIcon active size={24} />
                  </span>
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-2">
                      <h2
                        style={{
                          color: colors.text,
                          fontSize: typography.heading3.fontSize,
                          fontWeight: typography.heading3.fontWeight,
                        }}
                      >
                        Structured Personal Memory
                      </h2>
                      <Badge variant="success">Active</Badge>
                    </div>
                    <p style={{ color: colors.muted, fontSize: typography.body.fontSize }}>
                      Inspect entity-grouped facts, verify source excerpts, resolve conflicts, and
                      control what the AI Assistant treats as confirmed memory.
                    </p>
                  </div>
                </div>
                <ArrowRight aria-hidden="true" color={colors.secondary} size={18} />
              </div>
            </div>
          </GlassPanel>
        </button>

        <GlassPanel className="flex flex-col justify-between gap-4 lg:col-span-5" variant="secondary">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <ShieldCheck aria-hidden="true" color={colors.success} size={20} />
              <span
                style={{
                  color: colors.text,
                  fontSize: typography.heading3.fontSize,
                  fontWeight: typography.heading3.fontWeight,
                }}
              >
                Zero-Trust Row Level Security
              </span>
            </div>
            <Badge variant="neutral">Supabase RLS</Badge>
          </div>
          <p style={{ color: colors.muted, fontSize: typography.body.fontSize }}>
            All documents, memories, chats, and financial records are isolated to your verified
            account.
          </p>
          <div className="flex items-center justify-between border-t pt-3" style={{ borderColor: "rgba(255,255,255,0.08)" }}>
            <div className="flex items-center gap-2 text-xs" style={{ color: colors.muted }}>
              <ProductivityIcon size={16} />
              <span>Productivity (Planned)</span>
            </div>
            <Button onPress={() => router.push("/profile")} size="sm" variant="outline">
              Profile & Settings
            </Button>
          </div>
        </GlassPanel>
      </div>
    </div>
  );
}
