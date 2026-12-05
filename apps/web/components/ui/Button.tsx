"use client";

import type { ButtonHTMLAttributes, CSSProperties, ReactNode } from "react";
import { LoadingIndicator } from "./LoadingIndicator";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";

export type ButtonVariant = "primary" | "secondary" | "outline" | "ghost";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  "children" | "onClick" | "disabled" | "type"
> {
  children: string;
  onPress: () => void;
  variant?: ButtonVariant;
  size?: ButtonSize;
  disabled?: boolean;
  loading?: boolean;
  leadingIcon?: ReactNode;
  trailingIcon?: ReactNode;
  type?: ButtonHTMLAttributes<HTMLButtonElement>["type"];
}

const sizes: Record<ButtonSize, CSSProperties> = {
  sm: { minHeight: 44, paddingInline: spacing.md },
  md: { minHeight: 48, paddingInline: spacing.lg },
  lg: { minHeight: 56, paddingInline: spacing.xl },
};

const variants: Record<ButtonVariant, CSSProperties> = {
  primary: {
    backgroundColor: colors.primary,
    borderColor: colors.primary,
    color: colors.background,
  },
  secondary: { backgroundColor: colors.elevated, borderColor: colors.border, color: colors.text },
  outline: { backgroundColor: "transparent", borderColor: colors.border, color: colors.secondary },
  ghost: { backgroundColor: "transparent", borderColor: "transparent", color: colors.secondary },
};

export function Button({
  children,
  onPress,
  variant = "primary",
  size = "md",
  disabled = false,
  loading = false,
  leadingIcon,
  trailingIcon,
  type = "button",
  className = "",
  style,
  ...buttonProps
}: ButtonProps) {
  const unavailable = disabled || loading;

  return (
    <button
      {...buttonProps}
      aria-busy={loading}
      className={`inline-flex items-center justify-center border transition-colors hover:brightness-110 active:brightness-95 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-50 ${className}`}
      disabled={unavailable}
      onClick={onPress}
      style={{
        ...sizes[size],
        ...variants[variant],
        borderRadius: radius.md,
        fontFamily: typography.fontFamily.web,
        fontSize: typography.body.fontSize,
        fontWeight: typography.heading3.fontWeight,
        gap: spacing.sm,
        outlineColor: colors.primary,
        ...style,
      }}
      type={type}
    >
      {loading ? <LoadingIndicator size="sm" label="Loading" /> : leadingIcon}
      <span>{children}</span>
      {!loading && trailingIcon}
    </button>
  );
}
