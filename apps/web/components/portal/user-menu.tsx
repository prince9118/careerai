import { getMe } from "@/lib/api/server";

import type { NavItem } from "./nav-links";
import { UserMenuClient } from "./user-menu-client";

/** The account card: who is signed in, the sections that don't fit a phone tab bar, and sign out. */
export async function UserMenu({ extra = [] }: { extra?: NavItem[] }) {
  const me = await getMe();
  if (!me) return null;
  return (
    <UserMenuClient
      name={me.full_name}
      email={me.email}
      subtitle={me.company ? `${me.company.name} · ${me.company.role}` : "Candidate"}
      links={extra.map(({ href, label }) => ({ href, label }))}
    />
  );
}
