"use client";

import { SparklesIcon } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { useAction } from "@/lib/use-action";

export function AiConsentBanner() {
  const { run, pending } = useAction();
  return (
    <Alert>
      <SparklesIcon />
      <AlertTitle>Get more accurate resume import</AlertTitle>
      <AlertDescription className="grid gap-3">
        <p>
          Right now resumes are read on our servers with a basic parser, and nothing is sent to third parties.
          Allow AI processing to have our AI provider (OpenAI) read it instead. You can withdraw this any time
          in Settings.
        </p>
        <Button
          size="sm"
          className="w-fit"
          disabled={pending}
          onClick={() =>
            run(
              () =>
                api.POST("/api/v1/candidates/me/consents", {
                  body: { consent_type: "ai_processing", granted: true },
                }),
              { success: "AI processing enabled. Re-read a resume to use it." },
            )
          }
        >
          Allow AI processing
        </Button>
      </AlertDescription>
    </Alert>
  );
}
