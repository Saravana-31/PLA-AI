import type { AuthError, SupabaseClient, User } from "@supabase/supabase-js";

type SupabaseAuthClient = SupabaseClient["auth"];

export interface VerifiedServerSession {
  accessToken: string | null;
  user: User | null;
  error: AuthError | null;
  status: 401 | 503;
}

export const browserAuthOptions = {
  autoRefreshToken: false,
};

export async function getVerifiedUserSession(
  auth: SupabaseAuthClient,
): Promise<VerifiedServerSession> {
  const {
    data: { session },
    error: sessionError,
  } = await auth.getSession();
  if (sessionError) {
    if (sessionError.code === "refresh_token_not_found") {
      const { error: clearError } = await auth.signOut({ scope: "local" });
      return {
        accessToken: null,
        user: null,
        error: clearError ?? sessionError,
        status: clearError ? 503 : 401,
      };
    }
    return {
      accessToken: null,
      user: null,
      error: sessionError,
      status: sessionError.status === 401 || sessionError.status === 403 ? 401 : 503,
    };
  }
  if (!session) {
    return { accessToken: null, user: null, error: null, status: 401 };
  }

  const {
    data: { user },
    error,
  } = await auth.getUser(session.access_token);
  if (error || !user) {
    return {
      accessToken: null,
      user: null,
      error,
      status: error?.status === 401 || error?.status === 403 ? 401 : 503,
    };
  }
  return { accessToken: session.access_token, user, error: null, status: 401 };
}
