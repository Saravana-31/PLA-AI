import type { ReactNode } from "react";
import { ScrollView, StyleSheet } from "react-native";
import { colors, spacing } from "@pla-ai/design-tokens";

export function PageContainer({ children }: { children: ReactNode }) {
  return (
    <ScrollView
      contentContainerStyle={styles.content}
      keyboardShouldPersistTaps="handled"
      style={styles.scroll}
    >
      {children}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  scroll: { flex: 1, backgroundColor: colors.background },
  content: {
    flexGrow: 1,
    gap: spacing.xl,
    padding: spacing.lg,
    paddingBottom: spacing["2xl"],
  },
});
