import type { Metadata } from "next";

import { AssistantChat } from "@/components/assistant/chat";
import { serverApi } from "@/lib/api/server";

export const metadata: Metadata = { title: "Assistant" };

export default async function CandidateAssistantPage() {
  const { data: conversations = [] } = await (await serverApi()).GET("/api/v1/assistant/conversations");
  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Career assistant</h1>
        <p className="text-sm text-muted-foreground">
          Uses your profile and live job data. It can prepare applications and preference changes, but never
          acts without your confirmation.
        </p>
      </div>
      <AssistantChat
        portal="candidate"
        initialConversations={conversations}
        suggestions={[
          "What jobs match me?",
          "What should I learn next?",
          "How are my applications going?",
          "Find remote data jobs",
        ]}
      />
    </div>
  );
}
