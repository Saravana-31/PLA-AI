import { createServerClient } from "@supabase/ssr";
import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import { getSupabasePublicConfig } from "./lib/supabase/config";
import {
  getSafeAuthErrorDetails,
  isRejectedSupabaseCredential,
} from "./lib/supabase/session";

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
  const { pathname, searchParams } = request.nextUrl;
  const isAuthPage = pathname === "/login" || pathname === "/register";
  if (!isProtectedRoute(pathname) && !isAuthPage) {
    return NextResponse.next({ request });
  }

  const config = getSupabasePublicConfig();
  if (!config) {
    return NextResponse.next({ request });
  }

  let response = NextResponse.next({ request });
  const refreshedCookies = new Map<
    string,
    { name: string; value: string; options?: Parameters<typeof response.cookies.set>[0] }
  >();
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
          refreshedCookies.set(name, { name, value, options });
          response.cookies.set(name, value, options);
        });
      },
    },
  });

  const {
    data: { user },
    error,
  } = await supabase.auth.getUser();
  if (error) {
    const details = getSafeAuthErrorDetails(error);
    if (isRejectedSupabaseCredential(error)) {
      console.warn("Supabase session was rejected in proxy.", details);
      const { error: clearError } = await supabase.auth.signOut({ scope: "local" });
      if (clearError) {
        console.error("Could not clear the invalid Supabase session in proxy.", {
          ...getSafeAuthErrorDetails(clearError),
        });
        return NextResponse.json(
          { detail: "Authentication could not be completed." },
          { status: 503 },
        );
      }
    } else {
      console.error("Supabase session verification failed in proxy.", details);
      return NextResponse.json(
        { detail: "Authentication verification is temporarily unavailable." },
        { status: 503 },
      );
    }
  }

  if (isProtectedRoute(pathname) && !user) {
    const redirectUrl = request.nextUrl.clone();
    redirectUrl.pathname = "/login";
    redirectUrl.search = "";
    redirectUrl.searchParams.set("next", `${pathname}${request.nextUrl.search}`);
    const redirect = NextResponse.redirect(redirectUrl);
    refreshedCookies.forEach(({ name, value, options }) =>
      redirect.cookies.set(name, value, options),
    );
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
    refreshedCookies.forEach(({ name, value, options }) =>
      redirect.cookies.set(name, value, options),
    );
    return redirect;
  }

  return response;
}

export const config = {
  matcher: [
    "/((?!api/|auth/callback|_next/static|_next/image|favicon.ico|design-system|design-foundation).*)",
  ],
};
