import { redirect } from "next/navigation";

import { getMe } from "@/lib/api/server";
import { portalHome } from "@/lib/portal";

export type Portal = "candidate" | "company";

/** Server-side guard. UX only: the API independently authorizes every request. */
export async function PortalGate({ portal, children }: { portal: Portal; children: React.ReactNode }) {
  const me = await getMe();
  if (!me) redirect("/login");
  const allowed =
    portal === "candidate"
      ? me.account_type === "candidate"
      : me.account_type === "company_member" && me.company !== null && me.company !== undefined;
  if (!allowed) redirect(portalHome(me));
  return <>{children}</>;
}
