import type { ReactNode } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import type { StyleProp, TextStyle, ViewStyle } from "react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";

export type ButtonVariant = "primary" | "secondary" | "outline" | "ghost";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps {
  children: string;
  onPress: () => void;
  variant?: ButtonVariant;
  size?: ButtonSize;
  disabled?: boolean;
  loading?: boolean;
  leadingIcon?: ReactNode;
  trailingIcon?: ReactNode;
  accessibilityLabel?: string;
  style?: StyleProp<ViewStyle>;
  textStyle?: StyleProp<TextStyle>;
}

const sizeStyles: Record<ButtonSize, ViewStyle> = {
  sm: { minHeight: 44, paddingHorizontal: spacing.md },
  md: { minHeight: 48, paddingHorizontal: spacing.lg },
  lg: { minHeight: 56, paddingHorizontal: spacing.xl },
};

const variantStyles: Record<ButtonVariant, ViewStyle> = {
  primary: { backgroundColor: colors.primary, borderColor: colors.primary },
  secondary: { backgroundColor: colors.elevated, borderColor: colors.border },
  outline: { backgroundColor: "transparent", borderColor: colors.border },
  ghost: { backgroundColor: "transparent", borderColor: "transparent" },
};

const variantTextColors: Record<ButtonVariant, string> = {
  primary: colors.background,
  secondary: colors.text,
  outline: colors.secondary,
  ghost: colors.secondary,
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
  accessibilityLabel,
  style,
  textStyle,
}: ButtonProps) {
  const unavailable = disabled || loading;

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      accessibilityState={{ disabled: unavailable, busy: loading }}
      android_ripple={{ color: colors.border }}
      disabled={unavailable}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        sizeStyles[size],
        variantStyles[variant],
        unavailable && styles.disabled,
        pressed && !unavailable && styles.pressed,
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator size="small" color={variantTextColors[variant]} />
      ) : (
        leadingIcon
      )}
      <Text style={[styles.label, { color: variantTextColors[variant] }, textStyle]}>
        {children}
      </Text>
      {!loading && trailingIcon ? <View>{trailingIcon}</View> : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: spacing.sm,
    borderWidth: 1,
    borderRadius: radius.md,
  },
  label: {
    fontSize: typography.body.fontSize,
    fontWeight: typography.heading3.fontWeight,
    fontFamily: typography.fontFamily.native,
  },
  disabled: { opacity: 0.5 },
  pressed: { opacity: 0.78 },
});
