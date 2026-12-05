import { StyleSheet, Text, View } from "react-native";
import { colors, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Card } from "../components/ui";
import { PageContainer } from "../components/layout/PageContainer";
import { PageHeading } from "../components/layout/PageHeading";

const sections = [
  ["Appearance", "Theme and display preferences will be available here."],
  ["Account", "Account options will be available when authentication is introduced."],
  ["Privacy", "Privacy controls are planned for a future milestone."],
  ["Data management", "Data export and deletion controls are not available yet."],
  ["About PLA-AI", "Personal Life Intelligence Assistant."],
] as const;

export default function SettingsScreen() {
  return (
    <PageContainer>
      <PageHeading
        title="Settings"
        description="Settings are visual placeholders; preferences are not saved or applied."
      />
      <View style={styles.list}>
        {sections.map(([title, description]) => (
          <Card key={title}>
            <View style={styles.sectionHeading}>
              <Text style={styles.title}>{title}</Text>
              <Badge variant="neutral">{title === "About PLA-AI" ? "About" : "Planned"}</Badge>
            </View>
            <Text style={styles.description}>{description}</Text>
          </Card>
        ))}
      </View>
    </PageContainer>
  );
}

const styles = StyleSheet.create({
  list: { gap: spacing.md },
  sectionHeading: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: spacing.sm,
  },
  title: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
  description: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
  },
});
