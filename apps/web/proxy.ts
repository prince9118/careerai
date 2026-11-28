import { NextResponse, type NextRequest } from "next/server";

const API_URL = process.env.API_URL ?? "http://localhost:8000";
const PROTECTED = ["/candidate", "/company", "/onboarding"];

function cookiePair(setCookie: string): [string, string] {
  const [pair] = setCookie.split(";");
  const idx = pair.indexOf("=");
  return [pair.slice(0, idx).trim(), pair.slice(idx + 1).trim()];
}

/**
 * Optimistic session handling only; the API enforces real authorization.
 * - Renews an expired access token from the refresh cookie before the page renders,
 *   so Server Components see a valid session.
 * - Sends visitors without any session to /login on protected routes.
 */
export async function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const isProtected = PROTECTED.some((p) => pathname === p || pathname.startsWith(`${p}/`));
  const access = request.cookies.get("cp_access")?.value;
  const refresh = request.cookies.get("cp_refresh")?.value;

  if (!access && refresh) {
    const res = await fetch(`${API_URL}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { cookie: `cp_refresh=${refresh}` },
      cache: "no-store",
    }).catch(() => null);

    if (res?.ok) {
      const setCookies = res.headers.getSetCookie();
      // Let this very request see the new cookies…
      const jar = new Map(request.cookies.getAll().map((c) => [c.name, c.value]));
      for (const sc of setCookies) {
        const [name, value] = cookiePair(sc);
        jar.set(name, value);
      }
      const headers = new Headers(request.headers);
      headers.set("cookie", [...jar].map(([k, v]) => `${k}=${v}`).join("; "));
      const response = NextResponse.next({ request: { headers } });
      // …and store them in the browser.
      for (const sc of setCookies) response.headers.append("set-cookie", sc);
      return response;
    }
    if (isProtected) {
      const response = NextResponse.redirect(loginUrl(request, pathname + search));
      for (const name of ["cp_access", "cp_refresh", "cp_csrf"]) response.cookies.delete(name);
      return response;
    }
  }

  if (isProtected && !access && !refresh) {
    return NextResponse.redirect(loginUrl(request, pathname + search));
  }
  return NextResponse.next();
}

function loginUrl(request: NextRequest, next: string): URL {
  const url = new URL("/login", request.url);
  url.searchParams.set("next", next);
  return url;
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|ico)$).*)"],
};
