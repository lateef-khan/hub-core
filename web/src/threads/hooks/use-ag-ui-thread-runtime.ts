import { HttpAgent } from "@ag-ui/client";
import type { FeedbackAdapter } from "@assistant-ui/react";
import { useAgUiRuntime } from "@assistant-ui/react-ag-ui";
import { useMemo } from "react";

import { useHubAuth } from "@/auth/hub-auth-provider";
import { runFetch } from "@/shared/run-fetch";

import { useThreadSession } from "./use-thread-session";
import { composerAttachments } from "../composer-attachments.constant";

/**
 * The bridge between assistant-ui and AgentCore's AG-UI endpoint, for the signed-in chat.
 *
 * `@assistant-ui/react-ag-ui` drives the thread: it streams the run, holds the messages, and
 * answers approvals as AG-UI interrupts. What is ours is how a run leaves (see
 * `runFetch` in `shared/run-fetch.ts`) and which thread it runs on.
 */

/**
 * Binds assistant-ui to AgentCore's AG-UI endpoint for the open thread.
 *
 * `useRemoteThreadListRuntime` calls this once per thread, so the thread a run names is the open
 * one, made on the host on its first run. Its history comes from the thread list's adapters.
 *
 * @param endpoint The route the host mapped the AG-UI endpoint on.
 * @param feedback What keeps a press of assistant-ui's thumbs (see `createFeedbackSink`), when the chat has thumbs.
 * @returns The runtime to hand to the thread list.
 */
export function useAgUiThreadRuntime(endpoint: string, feedback?: FeedbackAdapter) {
  const { fetch: signedFetch } = useHubAuth();
  const openThread = useThreadSession();

  const agent = useMemo(
    () => new HttpAgent({ url: endpoint, fetch: runFetch(signedFetch, openThread) }),
    [endpoint, signedFetch, openThread],
  );

  return useAgUiRuntime({
    agent,
    adapters: { attachments: composerAttachments, ...(feedback ? { feedback } : {}) },
  });
}
