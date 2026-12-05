import { Stack } from "expo-router";
import { colors } from "@pla-ai/design-tokens";

export default function RootLayout() {
  return (
    <Stack
      screenOptions={{
        headerShown: false,
        contentStyle: { backgroundColor: colors.background },
      }}
    />
  );
}
