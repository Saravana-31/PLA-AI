"use client";

import { colors } from "@pla-ai/design-tokens";
import { Card } from "../../../components/ui";
import { ProfileEditor } from "../../../components/profile/ProfileEditor";

export default function ProfilePage() {
  return (
    <div className="max-w-3xl space-y-5">
      <ProfileEditor />

      <Card description="A personal intelligence workspace in development." title="About PLA-AI">
        <p style={{ color: colors.muted }}>Personal Life Intelligence Assistant.</p>
      </Card>
    </div>
  );
}
