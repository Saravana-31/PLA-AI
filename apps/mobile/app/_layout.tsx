import { SafeAreaProvider } from "react-native-safe-area-context";
import { StatusBar } from "react-native";
import { AuthGate } from "../components/auth/AuthGate";

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <StatusBar barStyle="light-content" />
      <AuthGate />
    </SafeAreaProvider>
  );
}
