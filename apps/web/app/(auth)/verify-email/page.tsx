import { Suspense } from "react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

import { VerifyEmail } from "./verify-email";

export default function VerifyEmailPage() {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl">
          <h1>Email verification</h1>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <Suspense fallback={<p className="text-sm text-muted-foreground">Verifying…</p>}>
          <VerifyEmail />
        </Suspense>
      </CardContent>
    </Card>
  );
}
