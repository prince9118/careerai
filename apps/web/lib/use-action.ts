"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { problemMessage } from "@/lib/api/types";

type Result = { error?: unknown };

/**
 * Runs an API mutation with a pending flag, toasts the outcome, and refreshes Server
 * Components so server-rendered data reflects the change.
 */
export function useAction() {
  const router = useRouter();
  const [pending, setPending] = useState(false);

  async function run(
    fn: () => Promise<Result>,
    opts: { success?: string; refresh?: boolean } = {},
  ): Promise<boolean> {
    setPending(true);
    try {
      const { error } = await fn();
      if (error) {
        toast.error(problemMessage(error));
        return false;
      }
      if (opts.success) toast.success(opts.success);
      if (opts.refresh !== false) router.refresh();
      return true;
    } finally {
      setPending(false);
    }
  }

  return { run, pending };
}
