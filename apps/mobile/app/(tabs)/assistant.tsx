import { MessagesSquare } from "lucide-react-native";
import { StyleSheet, Text, View } from "react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Card } from "../../components/ui";
import { FeaturePlaceholder } from "../../components/layout/FeaturePlaceholder";

export default function AssistantScreen() {
  return (
    <FeaturePlaceholder
      description="The AI conversation engine will be introduced in a future milestone."
      emptyDescription="Conversations are not available yet. This preview is illustrative only."
      emptyTitle="Assistant is planned"
      icon={<MessagesSquare color={colors.primary} size={28} />}
      title="Your AI Assistant"
    >
      <Card title="Conversation preview" description="A visual preview, not an active chat.">
        <View style={styles.preview}>
          <Badge variant="neutral">Preview only</Badge>
          <View style={[styles.bubble, styles.userBubble]}>
            <Text style={styles.bubbleText}>Your prompt will appear here.</Text>
          </View>
          <View style={[styles.bubble, styles.assistantBubble]}>
            <Text style={styles.bubbleText}>Assistant responses will appear here.</Text>
          </View>
        </View>
      </Card>
    </FeaturePlaceholder>
  );
}

const styles = StyleSheet.create({
  preview: { gap: spacing.md, paddingTop: spacing.sm },
  bubble: {
    maxWidth: "92%",
    padding: spacing.md,
    borderRadius: radius.md,
  },
  userBubble: { alignSelf: "flex-end", backgroundColor: colors.elevated },
  assistantBubble: { alignSelf: "flex-start", backgroundColor: colors.background },
  bubbleText: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
  },
});
