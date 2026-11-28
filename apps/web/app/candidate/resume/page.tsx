import type { Metadata } from "next";

import { serverApi } from "@/lib/api/server";

import { AiConsentBanner } from "./ai-consent-banner";
import { ResumeManager } from "./resume-manager";

export const metadata: Metadata = { title: "Resume" };

export default async function ResumePage() {
  const api = await serverApi();
  const [{ data: resumes = [] }, { data: consents = [] }] = await Promise.all([
    api.GET("/api/v1/candidates/me/resumes"),
    api.GET("/api/v1/candidates/me/consents"),
  ]);
  const aiConsent = consents.some((c) => c.consent_type === "ai_processing" && c.granted);

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Resume</h1>
        <p className="text-sm text-muted-foreground">
          Upload a PDF or Word resume (up to 5 MB). We read it and suggest profile updates you can review
          before anything changes.
        </p>
      </div>
      {!aiConsent && <AiConsentBanner />}
      <ResumeManager resumes={resumes} />
    </div>
  );
}
