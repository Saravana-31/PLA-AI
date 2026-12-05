import type { ReactNode } from "react";
import { StyleSheet, Text, View } from "react-native";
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

  return (
    <View
      accessibilityRole="text"
      style={[styles.badge, { borderColor: colors.border, backgroundColor: colors.elevated }]}
    >
      {showDot ? <View style={[styles.dot, { backgroundColor: color }]} /> : null}
      {icon}
      <Text style={[styles.label, { color }]}>{children}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    alignSelf: "flex-start",
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.xs,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs,
    borderWidth: 1,
    borderRadius: radius.xl,
  },
  dot: { width: 6, height: 6, borderRadius: radius.sm },
  label: {
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
});
