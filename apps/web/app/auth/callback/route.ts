import { NextResponse } from "next/server";
import { createServerSupabaseClient } from "../../../lib/supabase/server";

function safeNextPath(value: string | null, baseUrl: URL) {
  if (!value?.startsWith("/") || value.startsWith("//")) {
    return "/";
  }
  const target = new URL(value, baseUrl);
  return target.origin === baseUrl.origin
    ? `${target.pathname}${target.search}${target.hash}`
    : "/";
}

export async function GET(request: Request) {
  const url = new URL(request.url);
  const code = url.searchParams.get("code");
  if (!code) {
    return NextResponse.redirect(new URL("/login?verification=failed", url.origin));
  }

  const supabase = await createServerSupabaseClient();
  const { error } = await supabase.auth.exchangeCodeForSession(code);
  if (error) {
    return NextResponse.redirect(new URL("/login?verification=failed", url.origin));
  }

  return NextResponse.redirect(
    new URL(safeNextPath(url.searchParams.get("next"), url), url.origin),
  );
}
