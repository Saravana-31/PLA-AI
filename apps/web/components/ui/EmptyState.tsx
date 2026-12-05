import type { ReactNode } from "react";
import { colors, spacing, typography } from "@pla-ai/design-tokens";
import { Button } from "./Button";

export interface EmptyStateAction {
  label: string;
  onPress: () => void;
}

export interface EmptyStateProps {
  title: string;
  description?: string;
  icon?: ReactNode;
  action?: EmptyStateAction;
}

export function EmptyState({ title, description, icon, action }: EmptyStateProps) {
  return (
    <section
      className="flex w-full flex-col items-center justify-center text-center"
      style={{ gap: spacing.md, padding: spacing.xl }}
    >
      {icon ? <div style={{ marginBottom: spacing.xs }}>{icon}</div> : null}
      <h2
        style={{
          color: colors.text,
          fontFamily: typography.fontFamily.web,
          fontSize: typography.heading3.fontSize,
          fontWeight: typography.heading3.fontWeight,
        }}
      >
        {title}
      </h2>
      {description ? (
        <p
          className="max-w-sm"
          style={{
            color: colors.muted,
            fontFamily: typography.fontFamily.web,
            fontSize: typography.body.fontSize,
          }}
        >
          {description}
        </p>
      ) : null}
      {action ? (
        <Button onPress={action.onPress} size="sm">
          {action.label}
        </Button>
      ) : null}
    </section>
  );
}
