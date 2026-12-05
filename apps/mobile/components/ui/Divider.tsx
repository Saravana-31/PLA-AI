import { StyleSheet, View } from "react-native";
import type { StyleProp, ViewStyle } from "react-native";
import { colors } from "@pla-ai/design-tokens";

export interface DividerProps {
  orientation?: "horizontal" | "vertical";
  style?: StyleProp<ViewStyle>;
}

export function Divider({ orientation = "horizontal", style }: DividerProps) {
  return (
    <View
      accessible={false}
      style={[orientation === "horizontal" ? styles.horizontal : styles.vertical, style]}
    />
  );
}

const styles = StyleSheet.create({
  horizontal: { width: "100%", height: StyleSheet.hairlineWidth, backgroundColor: colors.border },
  vertical: {
    alignSelf: "stretch",
    width: StyleSheet.hairlineWidth,
    backgroundColor: colors.border,
  },
});
