"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { colors } from "@pla-ai/design-tokens";
import { Button } from "../ui";
import { getBrowserSupabaseClient } from "../../lib/supabase/browser";

export function LogoutButton() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleLogout() {
    setError("");
    setLoading(true);
    try {
      const { error: signOutError } = await getBrowserSupabaseClient().auth.signOut();
      if (signOutError) {
        setError("Sign out could not be completed. Please try again.");
        return;
      }
      router.replace("/login");
      router.refresh();
    } catch {
      setError("Sign out could not be completed. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-2">
      {error ? (
        <p role="alert" style={{ color: colors.error }}>
          {error}
        </p>
      ) : null}
      <Button
        className="w-full"
        disabled={loading}
        loading={loading}
        onPress={handleLogout}
        variant="secondary"
      >
        {loading ? "Signing out" : "Sign out"}
      </Button>
    </div>
  );
}
