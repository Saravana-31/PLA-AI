"use client";

import type { CSSProperties, KeyboardEvent, ReactNode } from "react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";

export type CardVariant = "default" | "elevated" | "interactive";

export interface CardProps {
  children?: ReactNode;
  title?: string;
  description?: string;
  variant?: CardVariant;
  onPress?: () => void;
  disabled?: boolean;
  accessibilityLabel?: string;
  className?: string;
  style?: CSSProperties;
}

const variantStyles: Record<CardVariant, CSSProperties> = {
  default: { backgroundColor: colors.surface },
  elevated: { backgroundColor: colors.elevated },
  interactive: { backgroundColor: colors.surface, borderColor: colors.primary },
};

export function Card({
  children,
  title,
  description,
  variant = "default",
  onPress,
  disabled = false,
  accessibilityLabel,
  className = "",
  style,
}: CardProps) {
  const isInteractive = Boolean(onPress);
  const canPress = isInteractive && !disabled;
  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (canPress && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      onPress?.();
    }
  };

  return (
    <div
      aria-disabled={isInteractive ? disabled || undefined : undefined}
      aria-label={isInteractive ? accessibilityLabel : undefined}
      className={`border ${canPress ? "cursor-pointer transition-colors hover:brightness-110 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2" : ""} ${isInteractive && disabled ? "cursor-not-allowed opacity-50" : ""} ${className}`}
      onClick={canPress ? onPress : undefined}
      onKeyDown={canPress ? handleKeyDown : undefined}
      role={isInteractive ? "button" : undefined}
      style={{
        padding: spacing.lg,
        borderRadius: radius.lg,
        borderColor: colors.border,
        fontFamily: typography.fontFamily.web,
        ...variantStyles[variant],
        ...(canPress ? { outlineColor: colors.primary } : {}),
        ...style,
      }}
      tabIndex={isInteractive ? (disabled ? -1 : 0) : undefined}
    >
      {title ? (
        <h3
          style={{
            color: colors.text,
            fontSize: typography.heading3.fontSize,
            fontWeight: typography.heading3.fontWeight,
            marginBottom: spacing.sm,
          }}
        >
          {title}
        </h3>
      ) : null}
      {description ? (
        <p
          style={{
            color: colors.muted,
            fontSize: typography.body.fontSize,
            marginBottom: spacing.md,
          }}
        >
          {description}
        </p>
      ) : null}
      {children}
    </div>
  );
}
