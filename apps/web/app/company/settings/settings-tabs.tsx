"use client";

import { MailIcon, Trash2Icon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { nativeSelectClass } from "@/components/company-fields";
import { FormError } from "@/components/forms";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api/client";
import type { AuditEntry, CompanyRole, InvitationOut, MemberOut } from "@/lib/api/types";
import { problemMessage } from "@/lib/api/types";

const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });
const dateTimeFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function SettingsTabs({
  meId,
  isAdmin,
  members,
  invitations,
  audit,
}: {
  meId: string;
  isAdmin: boolean;
  members: MemberOut[];
  invitations: InvitationOut[];
  audit: AuditEntry[];
}) {
  return (
    <Tabs defaultValue="team">
      <TabsList>
        <TabsTrigger value="team">Team</TabsTrigger>
        {isAdmin && <TabsTrigger value="audit">Audit log</TabsTrigger>}
      </TabsList>
      <TabsContent value="team" className="mt-4 grid gap-6">
        {isAdmin && <InviteCard invitations={invitations} />}
        <MembersCard meId={meId} isAdmin={isAdmin} members={members} />
      </TabsContent>
      {isAdmin && (
        <TabsContent value="audit" className="mt-4">
          <AuditCard entries={audit} />
        </TabsContent>
      )}
    </Tabs>
  );
}

function MembersCard({ meId, isAdmin, members }: { meId: string; isAdmin: boolean; members: MemberOut[] }) {
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);

  async function changeRole(userId: string, role: CompanyRole) {
    setBusy(userId);
    const { error } = await api.PATCH("/api/v1/company/members/{user_id}", {
      params: { path: { user_id: userId } },
      body: { role },
    });
    setBusy(null);
    if (error) toast.error(problemMessage(error));
    else toast.success("Role updated");
    router.refresh();
  }

  async function remove(member: MemberOut) {
    if (!window.confirm(`Remove ${member.full_name} from the company? They lose access immediately.`)) return;
    setBusy(member.user_id);
    const { error } = await api.DELETE("/api/v1/company/members/{user_id}", {
      params: { path: { user_id: member.user_id } },
    });
    setBusy(null);
    if (error) toast.error(problemMessage(error));
    else toast.success(`${member.full_name} was removed`);
    router.refresh();
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Members</CardTitle>
        <CardDescription>
          Admins manage the team and company profile; recruiters manage jobs and candidates.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>Role</TableHead>
              <TableHead className="hidden sm:table-cell">Joined</TableHead>
              {isAdmin && <TableHead className="w-12" />}
            </TableRow>
          </TableHeader>
          <TableBody>
            {members.map((m) => (
              <TableRow key={m.user_id}>
                <TableCell>
                  <div className="font-medium">
                    {m.full_name} {m.user_id === meId && <span className="text-muted-foreground">(you)</span>}
                  </div>
                  <div className="text-xs text-muted-foreground">{m.email}</div>
                </TableCell>
                <TableCell>
                  {isAdmin ? (
                    <select
                      aria-label={`Role for ${m.full_name}`}
                      className={`${nativeSelectClass} w-32`}
                      value={m.role}
                      disabled={busy === m.user_id}
                      onChange={(e) => changeRole(m.user_id, e.target.value as CompanyRole)}
                    >
                      <option value="admin">Admin</option>
                      <option value="recruiter">Recruiter</option>
                    </select>
                  ) : (
                    <Badge variant="secondary" className="capitalize">
                      {m.role}
                    </Badge>
                  )}
                </TableCell>
                <TableCell className="hidden text-muted-foreground sm:table-cell">
                  {dateFmt.format(new Date(m.joined_at))}
                </TableCell>
                {isAdmin && (
                  <TableCell>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Remove ${m.full_name}`}
                      disabled={busy === m.user_id}
                      onClick={() => remove(m)}
                    >
                      <Trash2Icon />
                    </Button>
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function InviteCard({ invitations }: { invitations: InvitationOut[] }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function invite(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    setPending(true);
    setError(null);
    const { error } = await api.POST("/api/v1/company/invitations", {
      body: { email: String(f.get("email")), role: f.get("role") as CompanyRole },
    });
    setPending(false);
    if (error) {
      setError(problemMessage(error));
      return;
    }
    form.reset();
    toast.success("Invitation sent");
    router.refresh();
  }

  async function revoke(inv: InvitationOut) {
    const { error } = await api.DELETE("/api/v1/company/invitations/{invitation_id}", {
      params: { path: { invitation_id: inv.id } },
    });
    if (error) toast.error(problemMessage(error));
    else toast.success(`Invitation to ${inv.email} revoked`);
    router.refresh();
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Invite teammates</CardTitle>
        <CardDescription>Invitations expire after 7 days and can be used once.</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        <form onSubmit={invite} className="grid gap-3 sm:grid-cols-[1fr_9rem_auto] sm:items-end">
          <div className="grid gap-1.5">
            <Label htmlFor="invite-email">Email</Label>
            <Input id="invite-email" name="email" type="email" required placeholder="name@company.com" />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="invite-role">Role</Label>
            <select id="invite-role" name="role" defaultValue="recruiter" className={nativeSelectClass}>
              <option value="recruiter">Recruiter</option>
              <option value="admin">Admin</option>
            </select>
          </div>
          <Button type="submit" disabled={pending}>
            <MailIcon />
            {pending ? "Sending…" : "Send invite"}
          </Button>
        </form>
        <FormError message={error} />
        {invitations.length > 0 && (
          <div className="grid gap-2">
            <p className="text-sm font-medium">Pending invitations</p>
            <ul className="divide-y rounded-lg border">
              {invitations.map((inv) => (
                <li key={inv.id} className="flex items-center gap-3 px-3 py-2 text-sm">
                  <span className="flex-1 truncate">{inv.email}</span>
                  <Badge variant="outline" className="capitalize">
                    {inv.role}
                  </Badge>
                  <span className="hidden text-xs text-muted-foreground sm:inline">
                    expires {dateFmt.format(new Date(inv.expires_at))}
                  </span>
                  <Button variant="ghost" size="sm" onClick={() => revoke(inv)}>
                    Revoke
                  </Button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

const ACTION_LABELS: Record<string, string> = {
  "company.created": "Created the company",
  "company.updated": "Updated the company profile",
  "member.invited": "Invited a member",
  "member.invitation_revoked": "Revoked an invitation",
  "member.joined": "Joined the company",
  "member.role_changed": "Changed a member's role",
  "member.removed": "Removed a member",
};

function describe(entry: AuditEntry): string {
  const m = entry.metadata as Record<string, unknown>;
  const base = ACTION_LABELS[entry.action] ?? entry.action;
  if (entry.action === "member.invited" && m.email) return `${base}: ${m.email} as ${m.role}`;
  if (entry.action === "member.role_changed") return `${base}: ${m.from} → ${m.to}`;
  if (entry.action === "company.updated" && Array.isArray(m.fields))
    return `${base} (${m.fields.join(", ")})`;
  return base;
}

function AuditCard({ entries }: { entries: AuditEntry[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Audit log</CardTitle>
        <CardDescription>Append-only record of sensitive actions in your company.</CardDescription>
      </CardHeader>
      <CardContent>
        {entries.length === 0 ? (
          <p className="text-sm text-muted-foreground">No activity yet.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>When</TableHead>
                <TableHead>Who</TableHead>
                <TableHead>What</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {entries.map((e) => (
                <TableRow key={e.id}>
                  <TableCell className="whitespace-nowrap text-muted-foreground">
                    {dateTimeFmt.format(new Date(e.created_at))}
                  </TableCell>
                  <TableCell>
                    {e.actor.name ?? (e.actor.type === "system" ? "System" : "Deleted user")}
                  </TableCell>
                  <TableCell>{describe(e)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
