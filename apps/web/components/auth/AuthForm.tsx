"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { AmbientBackground, Button, Card, Input } from "../ui";
import { PlaBrandMark } from "../ui/ModuleIcons";
import { getBrowserSupabaseClient } from "../../lib/supabase/browser";

type AuthMode = "login" | "register";

interface AuthFormProps {
  mode: AuthMode;
}

function getSafeNextPath() {
  const value = new URLSearchParams(window.location.search).get("next");
  if (!value?.startsWith("/") || value.startsWith("//")) {
    return "/";
  }
  const target = new URL(value, window.location.origin);
  return target.origin === window.location.origin
    ? `${target.pathname}${target.search}${target.hash}`
    : "/";
}

export function AuthForm({ mode }: AuthFormProps) {
  const router = useRouter();
  const isRegister = mode === "register";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const configurationMissing = !(
    process.env.NEXT_PUBLIC_SUPABASE_URL && process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
  );

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setNotice("");

    if (password.length < 8) {
      setError("Use a password with at least 8 characters.");
      return;
    }
    if (isRegister && password !== confirmPassword) {
      setError("The passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      const supabase = getBrowserSupabaseClient();
      if (isRegister) {
        const { data, error: authError } = await supabase.auth.signUp({
          email: email.trim(),
          password,
          options: {
            emailRedirectTo: `${window.location.origin}/auth/callback?next=/`,
          },
        });
        if (authError) {
          setError("Registration could not be completed. Check your details and try again.");
          return;
        }
        if (!data.session) {
          setNotice("If this address can be registered, check its inbox to confirm the account.");
          return;
        }
      } else {
        const { error: authError } = await supabase.auth.signInWithPassword({
          email: email.trim(),
          password,
        });
        if (authError) {
          setError("Email or password was not accepted. Check your details and try again.");
          return;
        }
      }

      router.replace(getSafeNextPath());
      router.refresh();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Authentication could not be completed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main
      className="relative flex min-h-screen items-center justify-center px-4 py-12"
      style={{ backgroundColor: colors.background }}
    >
      <AmbientBackground intensity="hero" />
      <div className="pla-page-enter relative z-10 grid w-full max-w-5xl grid-cols-1 items-center gap-10 lg:grid-cols-12">
        <div className="hidden space-y-5 lg:col-span-6 lg:block">
          <div
            className="overflow-hidden border"
            style={{
              borderRadius: radius.xl,
              borderColor: "rgba(139, 92, 246, 0.35)",
              boxShadow: "0 16px 40px rgba(8, 8, 16, 0.55)",
            }}
          >
            <img
              alt="PLA-AI — Think • Create • Achieve"
              className="block w-full object-cover"
              src="/pla-banner.png"
              style={{ maxHeight: 220 }}
            />
          </div>
          <span
            className="inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold uppercase tracking-widest"
            style={{
              borderColor: "rgba(139, 92, 246, 0.45)",
              backgroundColor: "rgba(139, 92, 246, 0.12)",
              color: colors.secondary,
            }}
          >
            PLA-AI Platform
          </span>
          <h2
            style={{
              color: colors.text,
              fontSize: typography.hero.fontSize,
              fontWeight: typography.hero.fontWeight,
              lineHeight: 1.08,
              letterSpacing: "-0.03em",
            }}
          >
            One intelligent workspace.{" "}
            <span
              style={{
                backgroundImage: `linear-gradient(135deg, ${colors.primaryBright}, ${colors.accent})`,
                WebkitBackgroundClip: "text",
                WebkitTextFillColor: "transparent",
              }}
            >
              Infinite possibilities.
            </span>
          </h2>
          <p className="max-w-md text-base leading-relaxed" style={{ color: colors.muted }}>
            Private document intelligence, cited conversational AI, structured personal memory, and
            personal finance—unified under your authenticated workspace.
          </p>
        </div>

        <Card
          className="w-full max-w-md justify-self-center lg:col-span-6"
          style={{ padding: spacing["2xl"], borderColor: "rgba(139, 92, 246, 0.35)" }}
        >
        <div className="mb-7 space-y-2">
          <Link
            className="inline-flex min-h-11 items-center gap-2.5 rounded-md focus-visible:outline focus-visible:outline-2"
            href="/"
            style={{
              color: colors.secondary,
              fontSize: typography.caption.fontSize,
              outlineColor: colors.primary,
            }}
          >
            <PlaBrandMark size={24} />
            <span className="font-semibold tracking-wide">PLA-AI</span>
          </Link>
          <h1
            style={{
              color: colors.text,
              fontSize: typography.heading2.fontSize,
              fontWeight: typography.heading2.fontWeight,
            }}
          >
            {isRegister ? "Create your account" : "Welcome back"}
          </h1>
          <p style={{ color: colors.muted }}>
            {isRegister
              ? "Create an account to access your private workspace."
              : "Sign in to continue to your private workspace."}
          </p>
        </div>

        {configurationMissing ? (
          <p
            className="mb-4 border p-3 text-sm"
            role="status"
            style={{
              backgroundColor: colors.elevated,
              borderColor: colors.border,
              borderRadius: radius.md,
              color: colors.warning,
            }}
          >
            Authentication is not configured. Set the web Supabase environment variables and
            restart.
          </p>
        ) : null}

        <form className="space-y-4" onSubmit={handleSubmit}>
          <Input
            autoComplete="email"
            label="Email"
            onChange={(event) => setEmail(event.target.value)}
            inputMode="email"
            required
            type="email"
            value={email}
          />
          <Input
            autoComplete={isRegister ? "new-password" : "current-password"}
            helperText={isRegister ? "At least 8 characters." : undefined}
            label="Password"
            onChange={(event) => setPassword(event.target.value)}
            required
            type="password"
            value={password}
          />
          {isRegister ? (
            <Input
              autoComplete="new-password"
              label="Confirm password"
              onChange={(event) => setConfirmPassword(event.target.value)}
              required
              type="password"
              value={confirmPassword}
            />
          ) : null}

          {error ? (
            <p className="text-sm" role="alert" style={{ color: colors.error }}>
              {error}
            </p>
          ) : null}
          {notice ? (
            <p className="text-sm" role="status" style={{ color: colors.success }}>
              {notice}
            </p>
          ) : null}

          <Button
            className="w-full"
            disabled={configurationMissing || submitting}
            loading={submitting}
            onPress={() => undefined}
            type="submit"
          >
            {submitting ? "Please wait" : isRegister ? "Create account" : "Sign in"}
          </Button>
        </form>

        <p className="mt-6 text-center text-sm" style={{ color: colors.muted }}>
          {isRegister ? "Already have an account? " : "New to PLA-AI? "}
          <Link
            className="rounded-sm underline underline-offset-4 focus-visible:outline focus-visible:outline-2"
            href={isRegister ? "/login" : "/register"}
            style={{ color: colors.secondary, outlineColor: colors.primary }}
          >
            {isRegister ? "Sign in" : "Create account"}
          </Link>
        </p>
        </Card>
      </div>
    </main>
  );
}
