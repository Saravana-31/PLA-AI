import { AppState, Platform } from "react-native";
import * as SecureStore from "expo-secure-store";
import { createClient } from "@supabase/supabase-js";

let supabaseClient: ReturnType<typeof createClient> | null = null;

export function getMobileSupabaseConfig() {
  const url = process.env.EXPO_PUBLIC_SUPABASE_URL?.trim();
  const publishableKey = process.env.EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY?.trim();
  return url && publishableKey ? { url, publishableKey } : null;
}

export function createMobileSupabaseClient() {
  if (supabaseClient) {
    return supabaseClient;
  }
  const config = getMobileSupabaseConfig();
  if (!config) {
    throw new Error(
      "Supabase is not configured. Set the mobile environment variables and restart.",
    );
  }

  const secureStorage = {
    getItem: (key: string) => SecureStore.getItemAsync(key),
    setItem: (key: string, value: string) =>
      Platform.OS === "ios"
        ? SecureStore.setItemAsync(key, value, {
            keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
          })
        : SecureStore.setItemAsync(key, value),
    removeItem: (key: string) => SecureStore.deleteItemAsync(key),
  };

  supabaseClient = createClient(config.url, config.publishableKey, {
    auth: {
      storage: secureStorage,
      autoRefreshToken: true,
      persistSession: true,
      detectSessionInUrl: false,
    },
  });

  if (Platform.OS !== "web") {
    AppState.addEventListener("change", (state) => {
      if (state === "active") {
        void supabaseClient?.auth.startAutoRefresh();
      } else {
        void supabaseClient?.auth.stopAutoRefresh();
      }
    });
  }

  return supabaseClient;
}
