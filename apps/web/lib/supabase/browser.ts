"use client";

import { createBrowserClient } from "@supabase/ssr";
import type { SupabaseClient } from "@supabase/supabase-js";
import { getSupabasePublicConfig } from "./config";
import { browserAuthOptions } from "./session";

let browserClient: SupabaseClient | undefined;

export function getBrowserSupabaseClient(): SupabaseClient {
  if (browserClient) {
    return browserClient;
  }
  const config = getSupabasePublicConfig();
  if (!config) {
    throw new Error("Supabase is not configured. Set the web environment variables and restart.");
  }
  browserClient = createBrowserClient(config.url, config.publishableKey, {
    auth: browserAuthOptions,
  });
  return browserClient;
}
