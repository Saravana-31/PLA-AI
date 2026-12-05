"use client";

import type { ButtonHTMLAttributes, CSSProperties, ReactNode } from "react";
import { colors, radius } from "@pla-ai/design-tokens";

export type IconButtonSize = "sm" | "md" | "lg";

export interface IconButtonProps extends Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  "children" | "onClick" | "disabled" | "type" | "aria-label"
> {
  icon: ReactNode;
  accessibilityLabel: string;
  onPress: () => void;
  size?: IconButtonSize;
  disabled?: boolean;
}

const sizes: Record<IconButtonSize, number> = { sm: 44, md: 48, lg: 56 };

export function IconButton({
  icon,
  accessibilityLabel,
  onPress,
  size = "md",
  disabled = false,
  className = "",
  style,
  ...buttonProps
}: IconButtonProps) {
  const buttonStyle: CSSProperties = {
    width: sizes[size],
    height: sizes[size],
    borderRadius: radius.md,
    backgroundColor: colors.elevated,
    color: colors.text,
    ...style,
  };

  return (
    <button
      {...buttonProps}
      aria-label={accessibilityLabel}
      className={`inline-flex shrink-0 items-center justify-center transition-opacity hover:opacity-80 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-45 ${className}`}
      disabled={disabled}
      onClick={onPress}
      style={{ ...buttonStyle, outlineColor: colors.primary }}
      type="button"
    >
      {icon}
    </button>
  );
}
