import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import type { SupabaseClient } from "@supabase/supabase-js";
import { getSupabasePublicConfig } from "./config";
import { getVerifiedUserSession } from "./session";
import type { VerifiedServerSession } from "./session";

export async function createServerSupabaseClient(): Promise<SupabaseClient> {
  const config = getSupabasePublicConfig();
  if (!config) {
    throw new Error("Supabase is not configured. Set the web environment variables and restart.");
  }

  const cookieStore = await cookies();
  return createServerClient(config.url, config.publishableKey, {
    cookies: {
      getAll() {
        return cookieStore.getAll();
      },
      setAll(cookiesToSet) {
        try {
          cookiesToSet.forEach(({ name, value, options }) => {
            cookieStore.set(name, value, options);
          });
        } catch {
          // Server Components cannot write cookies; proxy.ts refreshes their sessions.
        }
      },
    },
  });
}

export async function getVerifiedServerSession(): Promise<VerifiedServerSession> {
  const supabase = await createServerSupabaseClient();
  return getVerifiedUserSession(supabase.auth);
}
