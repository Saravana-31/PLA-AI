"use client";

import { useEffect, useState } from "react";
import { colors, spacing, typography } from "@pla-ai/design-tokens";
import { Avatar, Button, Card, Input, LoadingIndicator } from "../ui";

interface Profile {
  id: string;
  display_name: string | null;
  avatar_url: string | null;
  created_at: string;
  updated_at: string;
}

export function ProfileEditor() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [avatarUrl, setAvatarUrl] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    async function loadProfile() {
      try {
        const response = await fetch("/api/profile", {
          cache: "no-store",
          signal: controller.signal,
        });
        const payload = (await response.json()) as Profile | { detail?: string };
        if (!response.ok) {
          setError("Profile could not be loaded. Please try again later.");
          return;
        }
        const loadedProfile = payload as Profile;
        setProfile(loadedProfile);
        setDisplayName(loadedProfile.display_name ?? "");
        setAvatarUrl(loadedProfile.avatar_url ?? "");
      } catch (caught) {
        if (!controller.signal.aborted) {
          setError(
            caught instanceof Error ? "Profile could not be loaded." : "Profile is unavailable.",
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }
    void loadProfile();
    return () => controller.abort();
  }, []);

  async function saveProfile() {
    setError("");
    setNotice("");
    setSaving(true);
    try {
      const response = await fetch("/api/profile", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          display_name: displayName,
          avatar_url: avatarUrl.trim() || null,
        }),
      });
      const payload = (await response.json()) as Profile | { detail?: string };
      if (!response.ok) {
        setError(
          payload && "detail" in payload
            ? (payload.detail ?? "Profile update failed.")
            : "Profile update failed.",
        );
        return;
      }
      const updatedProfile = payload as Profile;
      setProfile(updatedProfile);
      setDisplayName(updatedProfile.display_name ?? "");
      setAvatarUrl(updatedProfile.avatar_url ?? "");
      setNotice("Profile updated.");
    } catch {
      setError("Profile service is unavailable. Please try again.");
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
        <p role="alert" style={{ color: colors.error }}>
          {error || "Profile could not be loaded."}
        </p>
      </Card>
    );
  }

  return (
    <Card>
      <div className="mb-5 flex items-center gap-4">
        <Avatar
          name={displayName || "PLA-AI user"}
          src={profile.avatar_url ?? undefined}
          size="lg"
        />
        <div className="min-w-0">
          <h2
            style={{
              color: colors.text,
              fontSize: typography.heading3.fontSize,
              fontWeight: typography.heading3.fontWeight,
            }}
          >
            {displayName || "Your profile"}
          </h2>
          <p className="break-all text-sm" style={{ color: colors.muted }}>
            Profile details are visible only to your authenticated account.
          </p>
        </div>
      </div>

      <div className="space-y-4">
        <Input
          label="Display name"
          maxLength={100}
          onChange={(event) => setDisplayName(event.target.value)}
          value={displayName}
        />
        <Input
          autoComplete="url"
          helperText="Optional. Use an https:// image URL."
          label="Avatar URL"
          onChange={(event) => setAvatarUrl(event.target.value)}
          type="text"
          value={avatarUrl}
        />
        {error ? (
          <p role="alert" style={{ color: colors.error }}>
            {error}
          </p>
        ) : null}
        {notice ? (
          <p role="status" style={{ color: colors.success }}>
            {notice}
          </p>
        ) : null}
        <Button
          disabled={saving}
          loading={saving}
          onPress={saveProfile}
          style={{ marginTop: spacing.xs }}
        >
          {saving ? "Saving profile" : "Save profile"}
        </Button>
      </div>
    </Card>
  );
}
