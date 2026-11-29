import { getMe } from "@/lib/api/server";

import { UserMenuClient } from "./user-menu-client";

export async function UserMenu() {
  const me = await getMe();
  if (!me) return null;
  return (
    <UserMenuClient
      name={me.full_name}
      email={me.email}
      subtitle={me.company ? `${me.company.name} · ${me.company.role}` : "Candidate"}
      settingsHref={me.company ? "/company/settings" : "/candidate/settings"}
    />
  );
}
