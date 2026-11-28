import { redirect } from "next/navigation";

import { getMe } from "@/lib/api/server";
import { portalHome } from "@/lib/portal";

/** Validates the session with the API (not just cookie presence) before redirecting. */
export async function RedirectIfSignedIn() {
  const me = await getMe();
  if (me) redirect(portalHome(me));
  return null;
}
