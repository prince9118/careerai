"use client";

import createClient from "openapi-fetch";

import type { paths } from "./schema";

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

function readCookie(name: string): string | undefined {
  return document.cookie
    .split("; ")
    .find((c) => c.startsWith(`${name}=`))
    ?.slice(name.length + 1);
}

function withCsrf(request: Request): Request {
  if (SAFE_METHODS.has(request.method)) return request;
  const token = readCookie("cp_csrf");
  if (!token) return request;
  const headers = new Headers(request.headers);
  headers.set("X-CSRF-Token", token);
  return new Request(request, { headers });
}

let refreshing: Promise<boolean> | null = null;

/** One shared refresh at a time; concurrent 401s wait for the same attempt. */
function refreshSession(): Promise<boolean> {
  refreshing ??= fetch("/api/v1/auth/refresh", { method: "POST", credentials: "same-origin" })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

async function apiFetch(input: Request): Promise<Response> {
  const retry = input.clone();
  const response = await fetch(withCsrf(input));
  if (response.status !== 401 || new URL(input.url).pathname.startsWith("/api/v1/auth/")) {
    return response;
  }
  // Access token expired: refresh once, then replay (the CSRF token rotates on refresh).
  if (!(await refreshSession())) return response;
  return fetch(withCsrf(retry));
}

/** Browser API client. Same-origin; cookies + CSRF handled automatically. */
export const api = createClient<paths>({
  baseUrl: typeof window === "undefined" ? "" : window.location.origin,
  credentials: "same-origin",
  fetch: apiFetch,
});
