import type { ReactNode } from "react";
import { Pressable, StyleSheet } from "react-native";
import type { StyleProp, ViewStyle } from "react-native";
import { colors, radius } from "@pla-ai/design-tokens";

export type IconButtonSize = "sm" | "md" | "lg";

export interface IconButtonProps {
  icon: ReactNode;
  accessibilityLabel: string;
  onPress: () => void;
  size?: IconButtonSize;
  disabled?: boolean;
  style?: StyleProp<ViewStyle>;
}

const sizes: Record<IconButtonSize, number> = { sm: 44, md: 48, lg: 56 };

export function IconButton({
  icon,
  accessibilityLabel,
  onPress,
  size = "md",
  disabled = false,
  style,
}: IconButtonProps) {
  return (
    <Pressable
      accessibilityLabel={accessibilityLabel}
      accessibilityRole="button"
      accessibilityState={{ disabled }}
      android_ripple={{ color: colors.border, borderless: true }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        { width: sizes[size], height: sizes[size] },
        disabled && styles.disabled,
        pressed && !disabled && styles.pressed,
        style,
      ]}
    >
      {icon}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: {
    alignItems: "center",
    justifyContent: "center",
    borderRadius: radius.md,
    backgroundColor: colors.elevated,
  },
  disabled: { opacity: 0.45 },
  pressed: { opacity: 0.75 },
});
