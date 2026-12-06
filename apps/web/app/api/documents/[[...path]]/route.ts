import { NextResponse } from "next/server";
import { getVerifiedServerSession } from "../../../../lib/supabase/server";

type RouteContext = { params: Promise<{ path?: string[] }> };

async function proxyDocumentRequest(request: Request, context: RouteContext) {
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
    return NextResponse.json({ detail: "Document API is not configured." }, { status: 503 });
  }

  const { path = [] } = await context.params;
  const endpoint = path.map((segment) => encodeURIComponent(segment)).join("/");
  const target = `${backendUrl.replace(/\/+$/, "")}/api/v1/documents${endpoint ? `/${endpoint}` : ""}`;
  const headers = new Headers({ Authorization: `Bearer ${auth.accessToken}` });
  let body: FormData | undefined;

  if (request.method === "POST") {
    try {
      body = await request.formData();
    } catch {
      return NextResponse.json({ detail: "Invalid multipart upload." }, { status: 400 });
    }
    if (!(body.get("file") instanceof File)) {
      return NextResponse.json({ detail: "Choose a PDF or TXT file to upload." }, { status: 400 });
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
      .catch(() => ({ detail: "Document request failed." }));
    return NextResponse.json(responseBody, { status: response.status });
  } catch (error) {
    console.error("Document backend request failed.", {
      method: request.method,
      path: new URL(request.url).pathname,
      error: error instanceof Error ? error.name : "UnknownError",
    });
    return NextResponse.json(
      { detail: "Document service is temporarily unavailable." },
      { status: 502 },
    );
  }
}

export async function GET(request: Request, context: RouteContext) {
  return proxyDocumentRequest(request, context);
}

export async function POST(request: Request, context: RouteContext) {
  return proxyDocumentRequest(request, context);
}

export async function DELETE(request: Request, context: RouteContext) {
  return proxyDocumentRequest(request, context);
}
