import { useEffect, useState } from "react";
import { ActivityIndicator, StyleSheet, Text, View } from "react-native";
import { useRouter } from "expo-router";
import * as Linking from "expo-linking";
import type { EmailOtpType } from "@supabase/supabase-js";
import { colors, typography } from "@pla-ai/design-tokens";
import { useAuth } from "../../contexts/AuthContext";

const allowedOtpTypes = new Set<EmailOtpType>([
  "signup",
  "invite",
  "magiclink",
  "recovery",
  "email_change",
  "email",
]);

export default function AuthCallbackScreen() {
  const router = useRouter();
  const { client } = useAuth();
  const [error, setError] = useState("");
  const url = Linking.useURL();

  useEffect(() => {
    if (!url || !client) {
      return;
    }
    const callbackUrlValue = url;
    const supabaseClient = client;
    let active = true;
    async function completeAuth() {
      const callbackUrl = new URL(callbackUrlValue);
      const code = callbackUrl.searchParams.get("code");
      const tokenHash = callbackUrl.searchParams.get("token_hash");
      const otpType = callbackUrl.searchParams.get("type") as EmailOtpType | null;
      const hashParams = new URLSearchParams(callbackUrl.hash.slice(1));
      const accessToken = hashParams.get("access_token");
      const refreshToken = hashParams.get("refresh_token");

      if (code) {
        return (await supabaseClient.auth.exchangeCodeForSession(code)).error;
      }
      if (tokenHash && otpType && allowedOtpTypes.has(otpType)) {
        return (await supabaseClient.auth.verifyOtp({ token_hash: tokenHash, type: otpType }))
          .error;
      }
      if (accessToken && refreshToken) {
        return (
          await supabaseClient.auth.setSession({
            access_token: accessToken,
            refresh_token: refreshToken,
          })
        ).error;
      }

      return new Error("The authentication link is incomplete or expired.");
    }

    async function handleCallback() {
      const authError = await completeAuth();
      if (active && authError) {
        setError(
          "This authentication link could not be verified. Request a new link and try again.",
        );
      } else if (active) {
        router.replace("/");
      }
    }
    void handleCallback().catch(() => {
      if (active) {
        setError(
          "This authentication link could not be verified. Request a new link and try again.",
        );
      }
    });

    return () => {
      active = false;
    };
  }, [client, router, url]);

  return (
    <View style={styles.container}>
      {error ? (
        <Text accessibilityRole="alert" style={styles.error}>
          {error}
        </Text>
      ) : (
        <ActivityIndicator color={colors.primary} size="large" />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    padding: 24,
    backgroundColor: colors.background,
  },
  error: {
    color: colors.error,
    textAlign: "center",
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
  },
});
