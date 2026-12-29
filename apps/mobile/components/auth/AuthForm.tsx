import { useState } from "react";
import { Image, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, View } from "react-native";
import plaBanner from "../../assets/pla-banner.png";
import { Link } from "expo-router";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { useAuth } from "../../contexts/AuthContext";
import { AmbientBackground, Button, Card, Input } from "../ui";

interface AuthFormProps {
  mode: "login" | "register";
}

export function AuthForm({ mode }: AuthFormProps) {
  const isRegister = mode === "register";
  const { configurationError, sessionError, signIn, signUp } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit() {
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
      if (isRegister) {
        const needsVerification = await signUp(email, password);
        if (needsVerification) {
          setNotice("If this address can be registered, check its inbox to confirm the account.");
        }
      } else {
        await signIn(email, password);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Authentication could not be completed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <KeyboardAvoidingView
      behavior={Platform.OS === "ios" ? "padding" : undefined}
      style={[styles.keyboard, { backgroundColor: colors.background }]}
    >
      <AmbientBackground />
      <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
        <Card style={styles.card}>
          <View style={styles.heading}>
            <Image
              accessibilityLabel="PLA-AI banner"
              resizeMode="cover"
              source={plaBanner}
              style={styles.banner}
            />
            <Text style={styles.brand}>PLA-AI</Text>
            <Text style={styles.title}>{isRegister ? "Create your account" : "Welcome back"}</Text>
            <Text style={styles.description}>
              {isRegister
                ? "Create an account to access your private workspace."
                : "Sign in to continue to your private workspace."}
            </Text>
          </View>

          {configurationError ? (
            <Text accessibilityRole="alert" style={styles.configError}>
              {configurationError}
            </Text>
          ) : null}
          {sessionError ? (
            <Text accessibilityRole="alert" style={styles.configError}>
              {sessionError}
            </Text>
          ) : null}

          <Input
            autoCapitalize="none"
            autoComplete="email"
            label="Email"
            onChangeText={setEmail}
            placeholder="you@example.com"
            type="email"
            value={email}
          />
          <Input
            autoCapitalize="none"
            autoComplete={isRegister ? "new-password" : "current-password"}
            helperText={isRegister ? "At least 8 characters." : undefined}
            label="Password"
            onChangeText={setPassword}
            placeholder="Password"
            type="password"
            value={password}
          />
          {isRegister ? (
            <Input
              autoCapitalize="none"
              autoComplete="new-password"
              label="Confirm password"
              onChangeText={setConfirmPassword}
              placeholder="Confirm password"
              type="password"
              value={confirmPassword}
            />
          ) : null}

          {error ? (
            <Text accessibilityRole="alert" style={styles.error}>
              {error}
            </Text>
          ) : null}
          {notice ? (
            <Text accessibilityRole="alert" style={styles.notice}>
              {notice}
            </Text>
          ) : null}

          <Button
            disabled={Boolean(configurationError)}
            loading={submitting}
            onPress={handleSubmit}
            style={styles.submit}
          >
            {submitting ? "Please wait" : isRegister ? "Create account" : "Sign in"}
          </Button>

          <Text style={styles.switchText}>
            {isRegister ? "Already have an account? " : "New to PLA-AI? "}
            <Link href={isRegister ? "/login" : "/register"} style={styles.link}>
              {isRegister ? "Sign in" : "Create account"}
            </Link>
          </Text>
        </Card>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  keyboard: { flex: 1, backgroundColor: colors.background },
  scroll: {
    flexGrow: 1,
    justifyContent: "center",
    padding: spacing.lg,
    paddingVertical: spacing["2xl"],
  },
  card: { width: "100%", maxWidth: 480, alignSelf: "center", gap: spacing.lg },
  heading: { gap: spacing.sm },
  banner: {
    width: "100%",
    height: 140,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: "rgba(139, 92, 246, 0.35)",
  },
  brand: {
    color: colors.secondary,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
  title: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.heading2.fontSize,
    fontWeight: typography.heading2.fontWeight,
  },
  description: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
    lineHeight: typography.body.fontSize * 1.5,
  },
  configError: {
    color: colors.warning,
    backgroundColor: colors.elevated,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: spacing.md,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  error: {
    color: colors.error,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  notice: {
    color: colors.success,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  submit: { width: "100%" },
  switchText: {
    color: colors.muted,
    textAlign: "center",
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  link: { color: colors.secondary, textDecorationLine: "underline" },
});
