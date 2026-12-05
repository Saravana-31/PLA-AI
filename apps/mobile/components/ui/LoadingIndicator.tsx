import { ActivityIndicator } from "react-native";
import { colors } from "@pla-ai/design-tokens";

export type LoadingIndicatorSize = "sm" | "md" | "lg";

export interface LoadingIndicatorProps {
  size?: LoadingIndicatorSize;
  label?: string;
  color?: string;
}

const sizes: Record<LoadingIndicatorSize, number> = { sm: 18, md: 26, lg: 36 };

export function LoadingIndicator({
  size = "md",
  label = "Loading",
  color = colors.primary,
}: LoadingIndicatorProps) {
  return (
    <ActivityIndicator
      accessibilityLabel={label}
      accessibilityRole="progressbar"
      accessibilityState={{ busy: true }}
      color={color}
      size={sizes[size]}
    />
  );
}
