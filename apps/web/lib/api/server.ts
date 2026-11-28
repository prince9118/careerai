import "server-only";

import createClient from "openapi-fetch";
import { cookies } from "next/headers";
import { cache } from "react";

import type { paths } from "./schema";
import type { Me } from "./types";

const API_URL = process.env.API_URL ?? "http://localhost:8000";

/** API client for Server Components; forwards the visitor's cookies. Reads the request. */
export async function serverApi() {
  const cookieHeader = (await cookies()).toString();
  return createClient<paths>({
    baseUrl: API_URL,
    headers: cookieHeader ? { cookie: cookieHeader } : {},
    cache: "no-store",
  });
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
