import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getMe, publicApi } from "@/lib/api/server";

import { AcceptInvitation } from "./accept-invitation";

export const metadata: Metadata = { title: "Invitation" };

export default function InvitePage({ params }: PageProps<"/invite/[token]">) {
  return (
    <Suspense fallback={<Skeleton className="h-64 w-full" />}>
      <Invitation params={params} />
    </Suspense>
  );
}

async function Invitation({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const [{ data: invite }, me] = await Promise.all([
    publicApi.GET("/api/v1/invitations/{token}", { params: { path: { token } } }),
    getMe(),
  ]);

  if (!invite) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="text-xl">
            <h1>Invitation unavailable</h1>
          </CardTitle>
          <CardDescription>
            This invitation is invalid, has expired, or was already used. Ask your company admin to send a new
            one.
          </CardDescription>
        </CardHeader>
      </Card>
    );
  }

  const here = `/invite/${token}`;
  let body: React.ReactNode;
  if (!me) {
    const register = `/register?type=company&email=${encodeURIComponent(invite.email)}&next=${encodeURIComponent(here)}`;
    body = (
      <div className="grid gap-2">
        <Link href={register} className={buttonVariants({ className: "h-9" })}>
          Create a company account
        </Link>
        <Link
          href={`/login?next=${encodeURIComponent(here)}`}
          className={buttonVariants({ variant: "outline", className: "h-9" })}
        >
          I already have an account
        </Link>
      </div>
    );
  } else if (me.account_type !== "company_member") {
    body = (
      <Notice>
        You&apos;re signed in with a candidate account. Log out and sign in with a company account to accept.
      </Notice>
    );
  } else if (me.email.toLowerCase() !== invite.email.toLowerCase()) {
    body = (
      <Notice>
        You&apos;re signed in as <strong>{me.email}</strong>, but this invitation is for{" "}
        <strong>{invite.email}</strong>.
      </Notice>
    );
  } else if (me.company) {
    body = <Notice>You already belong to {me.company.name}. Each account can join one company.</Notice>;
  } else {
    body = <AcceptInvitation token={token} />;
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl">
          <h1>Join {invite.company_name}</h1>
        </CardTitle>
        <CardDescription>
          You&apos;ve been invited as {invite.role === "admin" ? "an admin" : "a recruiter"} ({invite.email}).
        </CardDescription>
      </CardHeader>
      <CardContent>{body}</CardContent>
    </Card>
  );
}

function Notice({ children }: { children: React.ReactNode }) {
  return <p className="text-sm text-muted-foreground">{children}</p>;
}
