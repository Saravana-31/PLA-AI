import { NextResponse } from "next/server";
import { getVerifiedServerSession } from "../../../lib/supabase/server";

type ProfileMethod = "GET" | "PATCH";

async function proxyProfileRequest(request: Request, method: ProfileMethod) {
  let auth;
  try {
    auth = await getVerifiedServerSession();
  } catch {
    return NextResponse.json({ detail: "Authentication is not configured." }, { status: 503 });
  }
  if (!auth.user || !auth.accessToken) {
    return NextResponse.json(
      {
        detail:
          auth.status === 401
            ? "Authentication required."
            : "Authentication verification is temporarily unavailable.",
      },
      { status: auth.status },
    );
  }

  const backendUrl = process.env.API_BASE_URL?.trim();
  if (!backendUrl) {
    return NextResponse.json({ detail: "Profile API is not configured." }, { status: 503 });
  }

  let body: string | undefined;
  if (method === "PATCH") {
    let payload: unknown;
    try {
      payload = await request.json();
    } catch {
      return NextResponse.json({ detail: "Invalid JSON request body." }, { status: 400 });
    }
    if (
      typeof payload !== "object" ||
      payload === null ||
      Array.isArray(payload) ||
      Object.keys(payload).some((key) => key !== "display_name" && key !== "avatar_url")
    ) {
      return NextResponse.json(
        { detail: "Only display_name and avatar_url can be updated." },
        { status: 422 },
      );
    }
    body = JSON.stringify(payload);
  }

  try {
    const response = await fetch(`${backendUrl.replace(/\/+$/, "")}/api/v1/profile`, {
      method,
      headers: {
        Authorization: `Bearer ${auth.accessToken}`,
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      ...(body ? { body } : {}),
      cache: "no-store",
    });
    const responseBody = await response.json();
    return NextResponse.json(responseBody, { status: response.status });
  } catch (error) {
    console.error("Profile backend request failed.", {
      method,
      path: "/api/v1/profile",
      error: error instanceof Error ? error.name : "UnknownError",
    });
    return NextResponse.json(
      { detail: "Profile API is temporarily unavailable." },
      { status: 502 },
    );
  }
}

export async function GET(request: Request) {
  return proxyProfileRequest(request, "GET");
}

export async function PATCH(request: Request) {
  return proxyProfileRequest(request, "PATCH");
}
