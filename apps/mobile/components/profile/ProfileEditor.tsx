import { useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { colors, spacing, typography } from "@pla-ai/design-tokens";
import { useAuth } from "../../contexts/AuthContext";
import { getProfile, saveProfile } from "../../lib/profile-api";
import type { ProfileRecord } from "../../lib/profile-api";
import { Avatar, Button, Card, Input, LoadingIndicator } from "../ui";

export function ProfileEditor() {
  const { session, user } = useAuth();
  const [profile, setProfile] = useState<ProfileRecord | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [avatarUrl, setAvatarUrl] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    async function loadProfile() {
      if (!session?.access_token) {
        setError("Sign in again to load your profile.");
        setLoading(false);
        return;
      }
      try {
        const currentProfile = await getProfile(session.access_token);
        if (active) {
          setProfile(currentProfile);
          setDisplayName(currentProfile.display_name ?? "");
          setAvatarUrl(currentProfile.avatar_url ?? "");
        }
      } catch (caught) {
        if (active) {
          setError(caught instanceof Error ? caught.message : "Profile could not be loaded.");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }
    void loadProfile();
    return () => {
      active = false;
    };
  }, [session?.access_token]);

  async function handleSave() {
    if (!session?.access_token) {
      setError("Sign in again to update your profile.");
      return;
    }
    setError("");
    setNotice("");
    setSaving(true);
    try {
      const updatedProfile = await saveProfile(session.access_token, {
        display_name: displayName,
        avatar_url: avatarUrl.trim() || null,
      });
      setProfile(updatedProfile);
      setDisplayName(updatedProfile.display_name ?? "");
      setAvatarUrl(updatedProfile.avatar_url ?? "");
      setNotice("Profile updated.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Profile update failed.");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <Card>
        <LoadingIndicator label="Loading profile" />
      </Card>
    );
  }

  if (!profile) {
    return (
      <Card>
        <Text accessibilityRole="alert" style={styles.error}>
          {error || "Profile could not be loaded."}
        </Text>
      </Card>
    );
  }

  return (
    <Card>
      <View style={styles.identity}>
        <Avatar
          name={displayName || user?.email || "PLA-AI user"}
          size="lg"
          source={profile.avatar_url ? { uri: profile.avatar_url } : undefined}
        />
        <View style={styles.identityCopy}>
          <Text style={styles.title}>{displayName || "Your profile"}</Text>
          <Text style={styles.description}>{user?.email}</Text>
        </View>
      </View>
      <Input
        label="Display name"
        maxLength={100}
        onChangeText={setDisplayName}
        placeholder="Your name"
        value={displayName}
      />
      <Input
        autoCapitalize="none"
        autoComplete="url"
        helperText="Optional. Provide an HTTP or HTTPS image URL."
        label="Avatar URL"
        onChangeText={setAvatarUrl}
        placeholder="https://example.com/avatar.png"
        value={avatarUrl}
      />
      {error ? (
        <Text accessibilityRole="alert" style={styles.error}>
          {error}
        </Text>
      ) : null}
      {notice ? (
        <Text accessibilityRole="alert" style={styles.success}>
          {notice}
        </Text>
      ) : null}
      <Button disabled={saving} loading={saving} onPress={handleSave}>
        {saving ? "Saving profile" : "Save profile"}
      </Button>
    </Card>
  );
}

const styles = StyleSheet.create({
  identity: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  identityCopy: { flex: 1, gap: spacing.xs },
  title: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.heading3.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
  description: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  error: {
    color: colors.error,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  success: {
    color: colors.success,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
});
