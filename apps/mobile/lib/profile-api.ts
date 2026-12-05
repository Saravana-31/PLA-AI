export interface ProfileRecord {
  id: string;
  display_name: string | null;
  avatar_url: string | null;
  created_at: string;
  updated_at: string;
}

const PROFILE_REQUEST_TIMEOUT_MS = 10_000;

function getApiBaseUrl() {
  const value = process.env.EXPO_PUBLIC_API_BASE_URL?.trim();
  if (!value) {
    throw new Error("Profile API is not configured. Set EXPO_PUBLIC_API_BASE_URL and restart.");
  }
  return value.replace(/\/+$/, "");
}

async function requestProfile(
  accessToken: string,
  method: "GET" | "PATCH",
  payload?: Pick<ProfileRecord, "display_name" | "avatar_url">,
): Promise<ProfileRecord> {
  let response: Response;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), PROFILE_REQUEST_TIMEOUT_MS);
  try {
    response = await fetch(`${getApiBaseUrl()}/api/v1/profile`, {
      method,
      headers: {
        Authorization: `Bearer ${accessToken}`,
        ...(payload ? { "Content-Type": "application/json" } : {}),
      },
      ...(payload ? { body: JSON.stringify(payload) } : {}),
      signal: controller.signal,
    });
  } catch {
    if (controller.signal.aborted) {
      throw new Error("Profile request timed out. Check that the backend is reachable.");
    }
    throw new Error("Profile service is unavailable. Check that the backend is running.");
  } finally {
    clearTimeout(timeout);
  }

  const result = (await response.json().catch(() => null)) as
    ProfileRecord | { detail?: string } | null;
  if (!response.ok) {
    const detail = result && "detail" in result ? result.detail : undefined;
    throw new Error(detail ?? "Profile request failed.");
  }
  if (!result || !("id" in result)) {
    throw new Error("Profile service returned an invalid response.");
  }
  return result;
}

export function getProfile(accessToken: string) {
  return requestProfile(accessToken, "GET");
}

export function saveProfile(
  accessToken: string,
  payload: Pick<ProfileRecord, "display_name" | "avatar_url">,
) {
  return requestProfile(accessToken, "PATCH", payload);
}
