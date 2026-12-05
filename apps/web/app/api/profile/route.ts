import { NextResponse } from "next/server";
import { createServerSupabaseClient } from "../../../lib/supabase/server";

type ProfileMethod = "GET" | "PATCH";

async function proxyProfileRequest(request: Request, method: ProfileMethod) {
  let supabase;
  try {
    supabase = await createServerSupabaseClient();
  } catch {
    return NextResponse.json({ detail: "Authentication is not configured." }, { status: 503 });
  }

  const {
    data: { user },
    error: userError,
  } = await supabase.auth.getUser();
  if (userError || !user) {
    return NextResponse.json({ detail: "Authentication required." }, { status: 401 });
  }

  const {
    data: { session },
  } = await supabase.auth.getSession();
  if (!session) {
    return NextResponse.json({ detail: "Authentication required." }, { status: 401 });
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
        Authorization: `Bearer ${session.access_token}`,
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      ...(body ? { body } : {}),
      cache: "no-store",
    });
    const responseBody = await response.json();
    return NextResponse.json(responseBody, { status: response.status });
  } catch {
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
