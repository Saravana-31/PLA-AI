import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import type { Session, SupabaseClient, User } from "@supabase/supabase-js";
import { createMobileSupabaseClient } from "../lib/supabase";

interface AuthContextValue {
  client: SupabaseClient | null;
  session: Session | null;
  user: User | null;
  loading: boolean;
  configurationError: string | null;
  sessionError: string | null;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string) => Promise<boolean>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [client, setClient] = useState<SupabaseClient | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);
  const [configurationError, setConfigurationError] = useState<string | null>(null);
  const [sessionError, setSessionError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    let supabaseClient: SupabaseClient;
    try {
      supabaseClient = createMobileSupabaseClient();
      setClient(supabaseClient);
    } catch (error) {
      setConfigurationError(
        error instanceof Error ? error.message : "Supabase authentication is not configured.",
      );
      setLoading(false);
      return;
    }

    const {
      data: { subscription },
    } = supabaseClient.auth.onAuthStateChange((_event, nextSession) => {
      if (active) {
        setSession(nextSession);
      }
    });

    void supabaseClient.auth
      .getSession()
      .then(({ data, error }) => {
        if (!active) {
          return;
        }
        if (error) {
          setSessionError("The saved session could not be restored. Please sign in again.");
        }
        setSession(data.session);
        setLoading(false);
      })
      .catch(() => {
        if (active) {
          setSessionError("The saved session could not be restored. Please sign in again.");
          setSession(null);
          setLoading(false);
        }
      });

    return () => {
      active = false;
      subscription.unsubscribe();
    };
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      client,
      session,
      user: session?.user ?? null,
      loading,
      configurationError,
      sessionError,
      signIn: async (email, password) => {
        if (!client) {
          throw new Error(configurationError ?? "Supabase authentication is unavailable.");
        }
        const { error } = await client.auth.signInWithPassword({ email: email.trim(), password });
        if (error) {
          throw new Error("Email or password was not accepted. Check your details and try again.");
        }
      },
      signUp: async (email, password) => {
        if (!client) {
          throw new Error(configurationError ?? "Supabase authentication is unavailable.");
        }
        const redirectTo = process.env.EXPO_PUBLIC_AUTH_REDIRECT_URL ?? "pla-ai://auth/callback";
        const { data, error } = await client.auth.signUp({
          email: email.trim(),
          password,
          options: { emailRedirectTo: redirectTo },
        });
        if (error) {
          throw new Error("Registration could not be completed. Check your details and try again.");
        }
        return !data.session;
      },
      signOut: async () => {
        if (!client) {
          throw new Error(configurationError ?? "Supabase authentication is unavailable.");
        }
        const { error } = await client.auth.signOut();
        if (error) {
          throw new Error("Sign out could not be completed. Please try again.");
        }
      },
    }),
    [client, configurationError, loading, session, sessionError],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within AuthProvider.");
  }
  return context;
}
