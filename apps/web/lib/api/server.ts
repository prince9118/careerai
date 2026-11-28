import "server-only";

import createClient from "openapi-fetch";
import { cookies } from "next/headers";
import { cache } from "react";

import type { paths } from "./schema";
import type { Me } from "./types";

const API_URL = process.env.API_URL ?? "http://localhost:8000";

/** API client for Server Components; forwards the visitor's cookies. Reads the request. */
export async function serverApi() {
  const jar = await cookies();
  const cookieHeader = jar.toString();
  const headers: Record<string, string> = {};
  if (cookieHeader) headers.cookie = cookieHeader;
  // Server Components act inside the visitor's own request, so echoing their CSRF cookie is
  // legitimate (needed for read-style POSTs such as talent search).
  const csrf = jar.get("cp_csrf")?.value;
  if (csrf) headers["X-CSRF-Token"] = csrf;
  return createClient<paths>({ baseUrl: API_URL, headers, cache: "no-store" });
}

/** Client for public endpoints that need no session. */
export const publicApi = createClient<paths>({ baseUrl: API_URL, cache: "no-store" });

/** The signed-in user, or null. Deduplicated per request. */
export const getMe = cache(async (): Promise<Me | null> => {
  const api = await serverApi();
  const { data, response } = await api.GET("/api/v1/auth/me");
  if (response.status === 401) return null;
  if (!data) throw new Error(`Failed to load session (${response.status})`);
  return data;
});
