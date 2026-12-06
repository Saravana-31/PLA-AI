import type { ReactNode } from "react";
import { colors, spacing, typography } from "@pla-ai/design-tokens";
import { AppShell } from "../../components/layout/AppShell";
import { getSupabasePublicConfig } from "../../lib/supabase/config";

export const dynamic = "force-dynamic";

export default async function WorkspaceLayout({ children }: { children: ReactNode }) {
  if (!getSupabasePublicConfig()) {
    return (
      <main
        className="flex min-h-screen items-center justify-center px-5 text-center"
        style={{ color: colors.warning, padding: spacing.xl }}
      >
        <div className="max-w-lg space-y-3">
          <h1
            style={{
              color: colors.text,
              fontSize: typography.heading2.fontSize,
              fontWeight: typography.heading2.fontWeight,
            }}
          >
            Authentication is not configured
          </h1>
          <p>Set the web Supabase environment variables from apps/web/.env.example and restart.</p>
        </div>
      </main>
    );
  }
  return <AppShell>{children}</AppShell>;
}
