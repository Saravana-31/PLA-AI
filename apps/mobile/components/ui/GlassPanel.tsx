import type { ReactNode } from "react";
import { StyleSheet, View } from "react-native";
import type { StyleProp, ViewStyle } from "react-native";
import { colors, radius, spacing } from "@pla-ai/design-tokens";

export type GlassSurfaceVariant = "primary" | "secondary" | "floating" | "highlight";

export interface GlassPanelProps {
  children: ReactNode;
  variant?: GlassSurfaceVariant;
  style?: StyleProp<ViewStyle>;
}

const variantStyles: Record<GlassSurfaceVariant, ViewStyle> = {
  primary: {
    backgroundColor: "rgba(16, 16, 28, 0.84)",
    borderColor: "rgba(255, 255, 255, 0.12)",
  },
  secondary: {
    backgroundColor: "rgba(24, 24, 39, 0.78)",
    borderColor: "rgba(255, 255, 255, 0.08)",
  },
  floating: {
    backgroundColor: "rgba(12, 12, 22, 0.92)",
    borderColor: "rgba(139, 92, 246, 0.35)",
  },
  highlight: {
    backgroundColor: "rgba(28, 22, 48, 0.88)",
    borderColor: "rgba(168, 85, 247, 0.42)",
  },
};

export function GlassPanel({ children, variant = "primary", style }: GlassPanelProps) {
  return (
    <View style={[styles.panel, variantStyles[variant], style]}>
      <View pointerEvents="none" style={styles.topRefraction} />
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: {
    borderRadius: radius.xl,
    borderWidth: 1,
    padding: spacing.lg,
    overflow: "hidden",
    shadowColor: colors.primary,
    shadowOpacity: 0.14,
    shadowRadius: 16,
    shadowOffset: { width: 0, height: 8 },
    elevation: 4,
  },
  topRefraction: {
    position: "absolute",
    top: 0,
    left: 16,
    right: 16,
    height: 1,
    backgroundColor: "rgba(255, 255, 255, 0.16)",
  },
});
