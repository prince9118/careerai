import type { Me } from "@/lib/api/types";

/** Where a signed-in user belongs right now. */
export function portalHome(me: Me): string {
  if (me.account_type === "candidate") return "/candidate/dashboard";
  return me.company ? "/company/dashboard" : "/onboarding";
}

/** Must match the backend's CP_TERMS_VERSION; the API rejects outdated acceptances. */
export const TERMS_VERSION = "2026-11-01";
