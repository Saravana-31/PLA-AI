"use client";

import Link from "next/link";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Avatar, Button, Card } from "../../../components/ui";

export default function ProfilePage() {
  return (
    <div className="max-w-3xl space-y-5">
      <p style={{ color: colors.muted }}>
        Profile details are not available until authentication is introduced.
      </p>

      <Card>
        <div className="flex items-center gap-4">
          <Avatar initials="PL" name="PLA-AI" size="lg" />
          <div className="space-y-1">
            <h2
              style={{
                color: colors.text,
                fontSize: typography.heading3.fontSize,
                fontWeight: typography.heading3.fontWeight,
              }}
            >
              Profile placeholder
            </h2>
            <p style={{ color: colors.muted, fontSize: typography.caption.fontSize }}>
              No account is connected.
            </p>
          </div>
        </div>
      </Card>

      <div className="grid gap-3 sm:grid-cols-2">
        <Link
          className="flex min-h-11 items-center justify-center border px-4 text-sm focus-visible:outline focus-visible:outline-2"
          href="/productivity"
          style={{
            backgroundColor: colors.surface,
            borderColor: colors.border,
            borderRadius: radius.md,
            color: colors.text,
            outlineColor: colors.primary,
            padding: spacing.md,
          }}
        >
          Productivity
        </Link>
        <Link
          className="flex min-h-11 items-center justify-center border px-4 text-sm focus-visible:outline focus-visible:outline-2"
          href="/settings"
          style={{
            backgroundColor: colors.surface,
            borderColor: colors.border,
            borderRadius: radius.md,
            color: colors.text,
            outlineColor: colors.primary,
            padding: spacing.md,
          }}
        >
          Settings
        </Link>
      </div>

      <Card description="A personal intelligence workspace in development." title="About PLA-AI">
        <p style={{ color: colors.muted }}>Personal Life Intelligence Assistant.</p>
      </Card>

      <Card description="Unavailable until authentication is implemented." title="Sign out">
        <Button disabled onPress={() => undefined} variant="secondary">
          Sign out
        </Button>
      </Card>
    </div>
  );
}
