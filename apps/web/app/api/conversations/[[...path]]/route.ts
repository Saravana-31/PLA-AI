import { NextResponse } from "next/server";
import { getVerifiedServerSession } from "../../../../lib/supabase/server";

type RouteContext = { params: Promise<{ path?: string[] }> };

async function proxyConversationRequest(request: Request, context: RouteContext) {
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
    return NextResponse.json({ detail: "Conversation API is not configured." }, { status: 503 });
  }
  const { path = [] } = await context.params;
  const endpoint = path.map((segment) => encodeURIComponent(segment)).join("/");
  const target = `${backendUrl.replace(/\/+$/, "")}/api/v1/conversations${endpoint ? `/${endpoint}` : ""}`;
  const headers = new Headers({ Authorization: `Bearer ${auth.accessToken}` });
  let body: string | undefined;

  if (request.method === "POST") {
    const rawBody = await request.text();
    if (rawBody.length > 16_000) {
      return NextResponse.json({ detail: "Conversation request is too large." }, { status: 413 });
    }
    if (rawBody) {
      try {
        JSON.parse(rawBody);
      } catch {
        return NextResponse.json({ detail: "Invalid JSON request body." }, { status: 400 });
      }
      body = rawBody;
      headers.set("Content-Type", "application/json");
    }
  }

  try {
    const response = await fetch(target, {
      method: request.method,
      headers,
      ...(body ? { body } : {}),
      cache: "no-store",
    });
    if (response.status === 204) {
      return new NextResponse(null, { status: 204 });
    }
    const responseBody = await response
      .json()
      .catch(() => ({ detail: "Conversation request failed." }));
    return NextResponse.json(responseBody, { status: response.status });
  } catch (error) {
    console.error("Conversation backend request failed.", {
      method: request.method,
      path: new URL(request.url).pathname,
      error: error instanceof Error ? error.name : "UnknownError",
    });
    return NextResponse.json(
      { detail: "Conversation service is temporarily unavailable." },
      { status: 502 },
    );
  }
}

export async function GET(request: Request, context: RouteContext) {
  return proxyConversationRequest(request, context);
}

export async function POST(request: Request, context: RouteContext) {
  return proxyConversationRequest(request, context);
}

export async function DELETE(request: Request, context: RouteContext) {
  return proxyConversationRequest(request, context);
}
