"use client";

import type { CSSProperties, ReactNode } from "react";
import { radius, spacing, typography } from "@pla-ai/design-tokens";

export type GlassSurfaceVariant = "primary" | "secondary" | "floating" | "highlight";

export interface GlassPanelProps {
  children: ReactNode;
  variant?: GlassSurfaceVariant;
  interactive?: boolean;
  className?: string;
  style?: CSSProperties;
}

const variantClasses: Record<GlassSurfaceVariant, string> = {
  primary: "glass-primary",
  secondary: "glass-secondary",
  floating: "glass-floating",
  highlight: "glass-highlight",
};

export function GlassPanel({
  children,
  variant = "primary",
  interactive = false,
  className = "",
  style,
}: GlassPanelProps) {
  return (
    <div
      className={`${variantClasses[variant]} ${interactive ? "pla-card-interactive" : ""} ${className}`}
      style={{
        borderRadius: radius.xl,
        padding: spacing.lg,
        fontFamily: typography.fontFamily.web,
        ...style,
      }}
    >
      {children}
    </div>
  );
}
