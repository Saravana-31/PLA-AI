import type { ReactNode } from "react";
import { Platform, ScrollView, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, spacing } from "@pla-ai/design-tokens";
import { AmbientBackground } from "../ui/AmbientBackground";

interface PageContainerProps {
  children: ReactNode;
  scrollable?: boolean;
}

export function PageContainer({ children, scrollable = true }: PageContainerProps) {
  const insets = useSafeAreaInsets();
  const bottomClearance = Math.max(108, 96 + insets.bottom);

  return (
    <View style={styles.container}>
      <AmbientBackground />
      {scrollable ? (
        <ScrollView
          automaticallyAdjustKeyboardInsets={Platform.OS === "ios"}
          contentContainerStyle={[styles.content, { paddingBottom: bottomClearance }]}
          keyboardDismissMode="on-drag"
          keyboardShouldPersistTaps="handled"
          style={styles.scroll}
        >
          {children}
        </ScrollView>
      ) : (
        <View style={[styles.content, styles.nonScrollContent]}>{children}</View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  scroll: { flex: 1 },
  content: {
    flexGrow: 1,
    gap: spacing.xl,
    padding: spacing.lg,
  },
  nonScrollContent: {
    flex: 1,
    minHeight: 0,
    paddingBottom: 0,
  },
});
