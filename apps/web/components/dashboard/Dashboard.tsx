"use client";

import { useRouter } from "next/navigation";
import { Activity, Brain, Files, ListTodo, MessagesSquare, Plus, Upload } from "lucide-react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, Card, EmptyState } from "../ui";

const quickLinks = [
  {
    title: "AI Assistant",
    description: "A private assistant experience, planned for a future release.",
    icon: MessagesSquare,
    href: "/assistant",
  },
  {
    title: "Personal Memory",
    description: "A personal knowledge space, planned for a future release.",
    icon: Brain,
    href: "/memory",
  },
  {
    title: "Documents",
    description: "Document organization is planned for a future release.",
    icon: Files,
    href: "/documents",
  },
  {
    title: "Productivity",
    description: "Tasks and schedules are planned for a future release.",
    icon: ListTodo,
    href: "/productivity",
  },
] as const;

export function Dashboard() {
  const router = useRouter();

  return (
    <div className="space-y-8">
      <section aria-labelledby="welcome-heading" className="space-y-4">
        <Badge variant="info" showDot>
          Personal intelligence workspace
        </Badge>
        <div className="space-y-2">
          <h1
            id="welcome-heading"
            style={{
              color: colors.text,
              fontSize: typography.heading1.fontSize,
              fontWeight: typography.heading1.fontWeight,
            }}
          >
            Welcome to PLA-AI
          </h1>
          <p
            className="max-w-2xl"
            style={{ color: colors.muted, fontSize: typography.body.fontSize }}
          >
            A calm place for your personal knowledge, documents, and everyday thinking. The
            workspace is taking shape.
          </p>
        </div>
      </section>

      <section aria-labelledby="quick-access-heading" className="space-y-4">
        <h2
          id="quick-access-heading"
          style={{
            color: colors.secondary,
            fontSize: typography.heading3.fontSize,
            fontWeight: typography.heading3.fontWeight,
          }}
        >
          Quick access
        </h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {quickLinks.map(({ title, description, icon: Icon, href }) => (
            <Card
              key={href}
              accessibilityLabel={`Open ${title}`}
              className="h-full transition-colors hover:brightness-110 focus-visible:outline focus-visible:outline-2"
              onPress={() => router.push(href)}
              style={{ outlineColor: colors.primary }}
              variant="interactive"
            >
              <div className="flex items-start gap-4">
                <span
                  aria-hidden="true"
                  className="inline-flex h-11 w-11 shrink-0 items-center justify-center"
                  style={{
                    backgroundColor: colors.elevated,
                    borderRadius: radius.md,
                    color: colors.primary,
                  }}
                >
                  <Icon size={21} />
                </span>
                <div className="min-w-0 flex-1 space-y-2">
                  <h3
                    style={{
                      color: colors.text,
                      fontSize: typography.body.fontSize,
                      fontWeight: typography.heading3.fontWeight,
                    }}
                  >
                    {title}
                  </h3>
                  <p className="text-sm" style={{ color: colors.muted }}>
                    {description}
                  </p>
                  <Badge variant="neutral">Planned</Badge>
                </div>
              </div>
            </Card>
          ))}
        </div>
      </section>

      <section aria-labelledby="recent-activity-heading" className="space-y-4">
        <h2
          id="recent-activity-heading"
          style={{
            color: colors.secondary,
            fontSize: typography.heading3.fontSize,
            fontWeight: typography.heading3.fontWeight,
          }}
        >
          Recent activity
        </h2>
        <Card>
          <EmptyState
            description="Your recent activity will appear here after you start using PLA-AI."
            icon={<Activity aria-hidden="true" color={colors.muted} size={24} />}
            title="No activity yet"
          />
        </Card>
      </section>

      <section aria-labelledby="quick-actions-heading" className="space-y-4">
        <h2
          id="quick-actions-heading"
          style={{
            color: colors.secondary,
            fontSize: typography.heading3.fontSize,
            fontWeight: typography.heading3.fontWeight,
          }}
        >
          Quick actions
        </h2>
        <div className="flex flex-wrap gap-3">
          <Button
            leadingIcon={<MessagesSquare aria-hidden="true" color={colors.background} size={18} />}
            onPress={() => router.push("/assistant")}
          >
            Open Assistant
          </Button>
          <Button
            leadingIcon={<Plus aria-hidden="true" color={colors.secondary} size={18} />}
            onPress={() => router.push("/memory")}
            variant="secondary"
          >
            Add Memory
          </Button>
          <Button
            leadingIcon={<Upload aria-hidden="true" color={colors.secondary} size={18} />}
            onPress={() => router.push("/documents")}
            variant="secondary"
          >
            Upload Document
          </Button>
        </div>
        <p
          className="text-sm"
          style={{
            color: colors.muted,
            paddingInline: spacing.xs,
            fontSize: typography.caption.fontSize,
          }}
        >
          Memory and document actions are not available until those features are introduced.
        </p>
      </section>
    </div>
  );
}
