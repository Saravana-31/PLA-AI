import { SafeAreaProvider } from "react-native-safe-area-context";
import { AuthGate } from "../components/auth/AuthGate";

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <AuthGate />
    </SafeAreaProvider>
  );
}
