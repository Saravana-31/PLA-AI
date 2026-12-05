import { useRouter } from "expo-router";
import { Settings, UserRound } from "lucide-react-native";
import { StyleSheet, Text, View } from "react-native";
import { colors, spacing, typography } from "@pla-ai/design-tokens";
import { Avatar, Button, Card } from "../components/ui";
import { PageContainer } from "../components/layout/PageContainer";
import { PageHeading } from "../components/layout/PageHeading";

export default function ProfileScreen() {
  const router = useRouter();

  return (
    <PageContainer>
      <PageHeading
        title="Profile and menu"
        description="Profile details are not available until authentication is introduced."
      />

      <Card>
        <View style={styles.profile}>
          <Avatar initials="PL" name="PLA-AI" size="lg" />
          <View style={styles.profileCopy}>
            <Text style={styles.title}>Profile placeholder</Text>
            <Text style={styles.description}>No account is connected.</Text>
          </View>
        </View>
      </Card>

      <View style={styles.menu}>
        <Button
          leadingIcon={<UserRound color={colors.background} size={18} />}
          onPress={() => router.push("/productivity")}
        >
          Productivity
        </Button>
        <Button
          leadingIcon={<Settings color={colors.secondary} size={18} />}
          onPress={() => router.push("/settings")}
          variant="secondary"
        >
          Settings
        </Button>
      </View>

      <Card title="About PLA-AI" description="Personal Life Intelligence Assistant.">
        <Text style={styles.description}>A personal intelligence workspace in development.</Text>
      </Card>

      <Card title="Sign out" description="Unavailable until authentication is implemented.">
        <Button disabled onPress={() => undefined} variant="secondary">
          Sign out
        </Button>
      </Card>
    </PageContainer>
  );
}

const styles = StyleSheet.create({
  profile: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  profileCopy: { flex: 1, gap: spacing.xs },
  menu: { gap: spacing.sm },
  title: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
  description: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
});
