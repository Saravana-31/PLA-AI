import { useEffect } from "react";
import { Redirect, Stack, useRouter, useSegments } from "expo-router";
import { ActivityIndicator, StyleSheet, View } from "react-native";
import { colors } from "@pla-ai/design-tokens";
import { AuthProvider, useAuth } from "../../contexts/AuthContext";

export function AuthGate() {
  return (
    <AuthProvider>
      <ProtectedNavigator />
    </AuthProvider>
  );
}

function ProtectedNavigator() {
  const { session, loading } = useAuth();
  const segments = useSegments();
  const router = useRouter();
  const firstSegment = segments[0];
  const isAuthRoute = firstSegment === "(auth)";
  const isPublicRoute = firstSegment === "design-system" || firstSegment === "design-foundation";
  const isAuthCallback = firstSegment === "auth";

  useEffect(() => {
    if (loading || isPublicRoute || isAuthCallback) {
      return;
    }
    if (!session && !isAuthRoute) {
      router.replace("/login");
    } else if (session && isAuthRoute) {
      router.replace("/");
    }
  }, [isAuthCallback, isAuthRoute, isPublicRoute, loading, router, session]);

  if (loading) {
    return (
      <View style={styles.loading}>
        <ActivityIndicator color={colors.primary} size="large" />
      </View>
    );
  }

  if (!session && !isAuthRoute && !isPublicRoute && !isAuthCallback) {
    return <Redirect href="/login" />;
  }
  if (session && isAuthRoute) {
    return <Redirect href="/" />;
  }

  return (
    <Stack
      screenOptions={{
        contentStyle: { backgroundColor: colors.background },
        headerStyle: { backgroundColor: colors.background },
        headerTintColor: colors.text,
        headerTitleStyle: { color: colors.text },
        headerShadowVisible: false,
      }}
    >
      <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
      <Stack.Screen name="(auth)" options={{ headerShown: false }} />
      <Stack.Screen name="auth/callback" options={{ headerShown: false }} />
      <Stack.Screen name="profile" options={{ title: "Profile", headerRight: () => null }} />
      <Stack.Screen name="settings" options={{ title: "Settings" }} />
      <Stack.Screen name="finance" options={{ title: "Finance" }} />
      <Stack.Screen name="productivity" options={{ title: "Productivity" }} />
      <Stack.Screen name="design-system" options={{ title: "UI Component System" }} />
      <Stack.Screen name="design-foundation" options={{ title: "Design Foundation" }} />
    </Stack>
  );
}

const styles = StyleSheet.create({
  loading: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.background,
  },
});
