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

export function isRejectedSupabaseCredential(error: AuthError): boolean {
  return (
    error.code === "refresh_token_not_found" ||
    error.status === 400 ||
    error.status === 401 ||
    error.status === 403
  );
}

export function getSafeAuthErrorDetails(error: AuthError) {
  const message = error.message.toLowerCase();
  const reason = error.status === 429
    ? "rate_limited"
    : message.includes("refresh token")
      ? "refresh_token_rejected"
      : message.includes("jwt") || message.includes("access token")
        ? "access_token_rejected"
        : message.includes("api key") || message.includes("apikey")
          ? "api_key_rejected"
          : "auth_request_rejected";

  return {
    name: error.name,
    status: error.status,
    code: error.code,
    reason,
  };
}

export async function getVerifiedUserSession(
  auth: SupabaseAuthClient,
): Promise<VerifiedServerSession> {
  const {
    data: { session },
    error: sessionError,
  } = await auth.getSession();
  if (sessionError) {
    console.error("Supabase session retrieval failed.", {
      stage: "get_session",
      ...getSafeAuthErrorDetails(sessionError),
    });
    if (isRejectedSupabaseCredential(sessionError)) {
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
      status: 503,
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
    if (error) {
      console.error("Supabase user verification failed.", {
        stage: "get_user",
        ...getSafeAuthErrorDetails(error),
      });
    }
    if (error && isRejectedSupabaseCredential(error)) {
      const { error: clearError } = await auth.signOut({ scope: "local" });
      return {
        accessToken: null,
        user: null,
        error: clearError ?? error,
        status: clearError ? 503 : 401,
      };
    }
    return {
      accessToken: null,
      user: null,
      error,
      status: 503,
    };
  }
  return { accessToken: session.access_token, user, error: null, status: 401 };
}
