import { useRouter } from "expo-router";
import { Brain, Files, ListTodo, MessagesSquare, Plus, Upload } from "lucide-react-native";
import { StyleSheet, Text, View } from "react-native";
import { colors, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, Card, EmptyState } from "../../components/ui";
import { PageContainer } from "../../components/layout/PageContainer";
import { PageHeading } from "../../components/layout/PageHeading";

const quickLinks = [
  {
    title: "AI Assistant",
    description: "A private assistant experience, planned for a future release.",
    icon: MessagesSquare,
    route: "/assistant",
  },
  {
    title: "Personal Memory",
    description: "A personal knowledge space, planned for a future release.",
    icon: Brain,
    route: "/memory",
  },
  {
    title: "Documents",
    description: "Document organization is planned for a future release.",
    icon: Files,
    route: "/documents",
  },
  {
    title: "Productivity",
    description: "Tasks and schedules are planned for a future release.",
    icon: ListTodo,
    route: "/productivity",
  },
] as const;

export default function HomeScreen() {
  const router = useRouter();

  return (
    <PageContainer>
      <View style={styles.welcome}>
        <Badge variant="info" showDot>
          Personal intelligence workspace
        </Badge>
        <PageHeading
          title="Welcome to PLA-AI"
          description="A calm place for your personal knowledge, documents, and everyday thinking. The workspace is taking shape."
        />
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Quick access</Text>
        <View style={styles.cardRow}>
          {quickLinks.slice(0, 2).map((item) => (
            <QuickAccessCard key={item.title} {...item} onPress={() => router.push(item.route)} />
          ))}
        </View>
        <View style={styles.cardRow}>
          {quickLinks.slice(2).map((item) => (
            <QuickAccessCard key={item.title} {...item} onPress={() => router.push(item.route)} />
          ))}
        </View>
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Recent activity</Text>
        <Card>
          <EmptyState
            title="No activity yet"
            description="Your recent activity will appear here after you start using PLA-AI."
          />
        </Card>
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Quick actions</Text>
        <View style={styles.actions}>
          <Button
            leadingIcon={<MessagesSquare color={colors.background} size={18} />}
            onPress={() => router.push("/assistant")}
            style={styles.actionButton}
          >
            Open Assistant
          </Button>
          <Button
            leadingIcon={<Plus color={colors.secondary} size={18} />}
            onPress={() => router.push("/memory")}
            style={styles.actionButton}
            variant="secondary"
          >
            Add Memory
          </Button>
          <Button
            leadingIcon={<Upload color={colors.secondary} size={18} />}
            onPress={() => router.push("/documents")}
            style={styles.actionButton}
            variant="secondary"
          >
            Upload Document
          </Button>
        </View>
        <Text style={styles.helper}>
          Memory and document actions are not available until those features are introduced.
        </Text>
      </View>
    </PageContainer>
  );
}

function QuickAccessCard({
  title,
  description,
  icon: Icon,
  onPress,
}: {
  title: string;
  description: string;
  icon: typeof MessagesSquare;
  onPress: () => void;
}) {
  return (
    <Card
      accessibilityLabel={`Open ${title}`}
      onPress={onPress}
      style={styles.quickCard}
      variant="interactive"
    >
      <Icon color={colors.primary} size={22} />
      <Text style={styles.quickTitle}>{title}</Text>
      <Text style={styles.quickDescription}>{description}</Text>
      <Badge variant="neutral">Planned</Badge>
    </Card>
  );
}

const styles = StyleSheet.create({
  welcome: { gap: spacing.md },
  section: { gap: spacing.md },
  sectionTitle: {
    color: colors.secondary,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.heading3.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
  cardRow: { flexDirection: "row", gap: spacing.md },
  quickCard: { flex: 1, gap: spacing.sm },
  quickTitle: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
  quickDescription: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
    lineHeight: typography.caption.fontSize * 1.5,
  },
  actions: { gap: spacing.sm },
  actionButton: { width: "100%" },
  helper: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
});
