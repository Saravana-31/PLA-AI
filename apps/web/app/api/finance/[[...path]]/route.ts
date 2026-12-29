import { NextResponse } from "next/server";
import { getVerifiedServerSession } from "../../../../lib/supabase/server";

type RouteContext = { params: Promise<{ path?: string[] }> };

async function proxyFinanceRequest(request: Request, context: RouteContext) {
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
    return NextResponse.json({ detail: "Finance API is not configured." }, { status: 503 });
  }

  const { path = [] } = await context.params;
  const endpoint = path.map((segment) => encodeURIComponent(segment)).join("/");
  const search = new URL(request.url).search;
  const target = `${backendUrl.replace(/\/+$/, "")}/api/v1/finance${endpoint ? `/${endpoint}` : ""}${search}`;
  const headers = new Headers({ Authorization: `Bearer ${auth.accessToken}` });
  let body: BodyInit | undefined;

  if (request.method === "POST" || request.method === "PATCH") {
    const contentType = request.headers.get("content-type") || "";
    if (contentType.includes("multipart/form-data")) {
      const rawBuffer = await request.arrayBuffer();
      if (rawBuffer.byteLength > 15_500_000) {
        return NextResponse.json({ detail: "Statement file is too large." }, { status: 413 });
      }
      body = rawBuffer;
      headers.set("Content-Type", contentType);
    } else {
      const rawBody = await request.text();
      const maxBodyBytes = endpoint === "import/csv" ? 5_500_000 : 32_000;
      if (rawBody.length > maxBodyBytes) {
        return NextResponse.json({ detail: "Finance request is too large." }, { status: 413 });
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
      .catch(() => ({ detail: "Finance request failed." }));
    return NextResponse.json(responseBody, { status: response.status });
  } catch (error) {
    console.error("Finance backend request failed.", {
      method: request.method,
      path: new URL(request.url).pathname,
      error: error instanceof Error ? error.name : "UnknownError",
    });
    return NextResponse.json(
      { detail: "Finance service is temporarily unavailable." },
      { status: 502 },
    );
  }
}

export async function GET(request: Request, context: RouteContext) {
  return proxyFinanceRequest(request, context);
}

export async function POST(request: Request, context: RouteContext) {
  return proxyFinanceRequest(request, context);
}

export async function PATCH(request: Request, context: RouteContext) {
  return proxyFinanceRequest(request, context);
}

export async function DELETE(request: Request, context: RouteContext) {
  return proxyFinanceRequest(request, context);
}
