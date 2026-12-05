import type { CSSProperties, ReactNode } from "react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";

export type BadgeVariant = "success" | "warning" | "error" | "info" | "neutral";

export interface BadgeProps {
  children: string;
  variant?: BadgeVariant;
  showDot?: boolean;
  icon?: ReactNode;
}

const variantColors: Record<BadgeVariant, string> = {
  success: colors.success,
  warning: colors.warning,
  error: colors.error,
  info: colors.information,
  neutral: colors.muted,
};

export function Badge({ children, variant = "neutral", showDot = false, icon }: BadgeProps) {
  const color = variantColors[variant];
  const style: CSSProperties = {
    backgroundColor: colors.elevated,
    borderColor: colors.border,
    borderRadius: radius.xl,
    color,
    fontFamily: typography.fontFamily.web,
    fontSize: typography.caption.fontSize,
    fontWeight: typography.heading3.fontWeight,
    gap: spacing.xs,
    padding: `${spacing.xs}px ${spacing.sm}px`,
  };

  return (
    <span className="inline-flex items-center border" style={style}>
      {showDot ? (
        <span
          aria-hidden="true"
          className="rounded-full"
          style={{ width: 6, height: 6, backgroundColor: color }}
        />
      ) : null}
      {icon}
      {children}
    </span>
  );
}
