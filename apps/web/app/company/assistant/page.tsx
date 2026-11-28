import type { Metadata } from "next";

import { AssistantChat } from "@/components/assistant/chat";
import { serverApi } from "@/lib/api/server";

export const metadata: Metadata = { title: "Assistant" };

export default async function CompanyAssistantPage() {
  const { data: conversations = [] } = await (await serverApi()).GET("/api/v1/assistant/conversations");
  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Recruiting assistant</h1>
        <p className="text-sm text-muted-foreground">
          Ranks candidates, summarises your pipeline and drafts outreach. Contact requests and stage changes
          always need your confirmation.
        </p>
      </div>
      <AssistantChat
        portal="company"
        initialConversations={conversations}
        suggestions={[
          "Top candidates for my newest job",
          "Summarise my pipeline",
          "Find Python engineers",
          "What are my jobs?",
        ]}
      />
    </div>
  );
}
