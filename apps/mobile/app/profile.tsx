import { useState } from "react";
import { useRouter } from "expo-router";
import { Brain, FileText, Settings, Wallet } from "lucide-react-native";
import { StyleSheet, Text, View } from "react-native";
import { colors, spacing, typography } from "@pla-ai/design-tokens";
import { Button, Card } from "../components/ui";
import { ProfileEditor } from "../components/profile/ProfileEditor";
import { PageContainer } from "../components/layout/PageContainer";
import { PageHeading } from "../components/layout/PageHeading";
import { useAuth } from "../contexts/AuthContext";

export default function ProfileScreen() {
  const router = useRouter();
  const { signOut } = useAuth();
  const [error, setError] = useState("");
  const [signingOut, setSigningOut] = useState(false);

  async function handleSignOut() {
    setError("");
    setSigningOut(true);
    try {
      await signOut();
      router.replace("/login");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Sign out could not be completed.");
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <PageContainer>
      <PageHeading
        title="Profile and menu"
        description="Manage the profile associated with your authenticated account."
      />

      <ProfileEditor />

      <View style={styles.menu}>
        <Button
          leadingIcon={<FileText color={colors.background} size={18} />}
          onPress={() => router.push("/documents")}
        >
          Documents
        </Button>
        <Button
          leadingIcon={<Brain color={colors.secondary} size={18} />}
          onPress={() => router.push("/memory")}
          variant="secondary"
        >
          Memory
        </Button>
        <Button
          leadingIcon={<Wallet color={colors.secondary} size={18} />}
          onPress={() => router.push("/finance")}
          variant="secondary"
        >
          Finance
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
        <Text style={styles.aboutText}>A personal intelligence workspace in development.</Text>
      </Card>

      <Card title="Account">
        {error ? (
          <Text accessibilityRole="alert" style={styles.error}>
            {error}
          </Text>
        ) : null}
        <Button
          disabled={signingOut}
          loading={signingOut}
          onPress={handleSignOut}
          variant="secondary"
        >
          {signingOut ? "Signing out" : "Sign out"}
        </Button>
      </Card>
    </PageContainer>
  );
}

const styles = StyleSheet.create({
  menu: { gap: spacing.sm },
  error: {
    color: colors.error,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  aboutText: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
});
