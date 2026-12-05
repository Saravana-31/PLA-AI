import { createServerClient } from "@supabase/ssr";
import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import { getSupabasePublicConfig } from "./lib/supabase/config";

const protectedRoutes = [
  "/",
  "/assistant",
  "/memory",
  "/documents",
  "/productivity",
  "/settings",
  "/profile",
];

function isProtectedRoute(pathname: string) {
  return protectedRoutes.some((route) =>
    route === "/" ? pathname === "/" : pathname === route || pathname.startsWith(`${route}/`),
  );
}

function getSafeNextPath(value: string | null, baseUrl: URL) {
  if (!value?.startsWith("/") || value.startsWith("//")) {
    return "/";
  }
  const target = new URL(value, baseUrl);
  return target.origin === baseUrl.origin
    ? `${target.pathname}${target.search}${target.hash}`
    : "/";
}

export async function proxy(request: NextRequest) {
  const config = getSupabasePublicConfig();
  if (!config) {
    return NextResponse.next({ request });
  }

  let response = NextResponse.next({ request });
  const supabase = createServerClient(config.url, config.publishableKey, {
    cookies: {
      getAll() {
        return request.cookies.getAll();
      },
      setAll(cookiesToSet) {
        cookiesToSet.forEach(({ name, value }) => {
          request.cookies.set(name, value);
        });
        response = NextResponse.next({ request });
        cookiesToSet.forEach(({ name, value, options }) => {
          response.cookies.set(name, value, options);
        });
      },
    },
  });

  const {
    data: { user },
  } = await supabase.auth.getUser();
  const { pathname, searchParams } = request.nextUrl;
  const isAuthPage = pathname === "/login" || pathname === "/register";

  if (isProtectedRoute(pathname) && !user) {
    const redirectUrl = request.nextUrl.clone();
    redirectUrl.pathname = "/login";
    redirectUrl.search = "";
    redirectUrl.searchParams.set("next", `${pathname}${request.nextUrl.search}`);
    const redirect = NextResponse.redirect(redirectUrl);
    response.cookies.getAll().forEach((cookie) => redirect.cookies.set(cookie));
    return redirect;
  }

  if (isAuthPage && user) {
    const redirectUrl = request.nextUrl.clone();
    const safeNextPath = getSafeNextPath(searchParams.get("next"), request.nextUrl);
    const nextUrl = new URL(safeNextPath, request.nextUrl);
    redirectUrl.pathname = nextUrl.pathname;
    redirectUrl.search = nextUrl.search;
    redirectUrl.hash = "";
    const redirect = NextResponse.redirect(redirectUrl);
    response.cookies.getAll().forEach((cookie) => redirect.cookies.set(cookie));
    return redirect;
  }

  return response;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|design-system|design-foundation).*)"],
};
