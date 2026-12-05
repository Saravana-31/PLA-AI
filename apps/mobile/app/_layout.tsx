import { Stack } from "expo-router";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { colors } from "@pla-ai/design-tokens";
import { ProfileMenuButton } from "../components/navigation/ProfileMenuButton";

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <Stack
        screenOptions={{
          contentStyle: { backgroundColor: colors.background },
          headerRight: () => <ProfileMenuButton />,
          headerStyle: { backgroundColor: colors.background },
          headerTintColor: colors.text,
          headerTitleStyle: { color: colors.text },
          headerShadowVisible: false,
        }}
      >
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen name="profile" options={{ title: "Profile", headerRight: () => null }} />
        <Stack.Screen name="settings" options={{ title: "Settings" }} />
        <Stack.Screen name="productivity" options={{ title: "Productivity" }} />
        <Stack.Screen name="design-system" options={{ title: "UI Component System" }} />
      </Stack>
    </SafeAreaProvider>
  );
}
