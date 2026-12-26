import type { ReactNode } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import type { StyleProp, ViewStyle } from "react-native";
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
  style?: StyleProp<ViewStyle>;
}

export function Card({
  children,
  title,
  description,
  variant = "default",
  onPress,
  disabled = false,
  accessibilityLabel,
  style,
}: CardProps) {
  const content = (
    <>
      {title ? <Text style={styles.title}>{title}</Text> : null}
      {description ? <Text style={styles.description}>{description}</Text> : null}
      {children}
    </>
  );
  const activeVariant = variant === "interactive" && !onPress ? "default" : variant;
  const cardStyle = [
    styles.card,
    variantStyles[activeVariant],
    disabled && onPress && styles.disabled,
    style,
  ];

  if (onPress) {
    return (
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={accessibilityLabel}
        accessibilityState={{ disabled }}
        disabled={disabled}
        onPress={onPress}
        style={({ pressed }) => [cardStyle, pressed && !disabled && styles.pressed]}
      >
        {content}
      </Pressable>
    );
  }

  return <View style={cardStyle}>{content}</View>;
}

const variantStyles: Record<CardVariant, ViewStyle> = {
  default: { backgroundColor: "rgba(16, 16, 28, 0.9)" },
  elevated: { backgroundColor: "rgba(24, 24, 39, 0.94)" },
  interactive: { backgroundColor: "rgba(16, 16, 28, 0.92)", borderColor: "rgba(139, 92, 246, 0.45)" },
};

const styles = StyleSheet.create({
  card: {
    padding: spacing.lg,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
    gap: spacing.sm,
  },
  title: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.heading3.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
  description: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
  },
  disabled: { opacity: 0.5 },
  pressed: { opacity: 0.8 },
});
