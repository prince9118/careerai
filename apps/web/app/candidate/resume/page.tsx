import type { Metadata } from "next";

import { serverApi } from "@/lib/api/server";

import { ResumeManager } from "./resume-manager";

export const metadata: Metadata = { title: "Resume" };

export default async function ResumePage() {
  const api = await serverApi();
  const { data: resumes = [] } = await api.GET("/api/v1/candidates/me/resumes");
  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Resume</h1>
        <p className="text-sm text-muted-foreground">
          Upload a PDF or Word resume (up to 5 MB). Your primary resume is the one attached to applications by
          default.
        </p>
      </div>
      <ResumeManager resumes={resumes} />
    </div>
  );
}
