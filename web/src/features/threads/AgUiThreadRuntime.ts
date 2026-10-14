import { HttpAgent } from "@ag-ui/client";
import {
  CompositeAttachmentAdapter,
  SimpleImageAttachmentAdapter,
  SimpleTextAttachmentAdapter,
  type CompleteAttachment,
  type PendingAttachment,
} from "@assistant-ui/react";
import { useAgUiRuntime } from "@assistant-ui/react-ag-ui";
import { useMemo } from "react";

import { useHubAuth } from "@/auth/HubAuthProvider";
import { runFetch } from "@/lib/agui/runRequest";

import { useThreadSession } from "./AgentCoreThreadListAdapter";

/**
 * The bridge between assistant-ui and AgentCore's AG-UI endpoint, for the signed-in chat.
 *
 * `@assistant-ui/react-ag-ui` drives the thread: it streams the run, holds the messages, and
 * answers approvals as AG-UI interrupts. What is ours is how a run leaves (see
 * {@link ../../lib/agui/runRequest.ts}) and which thread it runs on.
 */

/**
 * The image adapter, with the picked file's name on the picture it sends. assistant-ui's own
 * leaves the name off, so AgentCore would file the upload as "image" and the history route would
 * hand it back under that name.
 */
class NamedImageAttachmentAdapter extends SimpleImageAttachmentAdapter {
  override async send(attachment: PendingAttachment): Promise<CompleteAttachment> {
    const sent = await super.send(attachment);

    return {
      ...sent,
      content: sent.content.map((part) =>
        part.type === "image" ? { ...part, filename: attachment.name } : part,
      ),
    };
  }
}

/**
 * What the composer accepts when someone attaches a file.
 *
 * Without this the composer has no attachment support at all: assistant-ui reads the capability off
 * the presence of this adapter. Built once: both adapters are stateless. The image adapter is first
 * because the order decides which one claims a file, and the text adapter's list is the narrower.
 * A picture goes up as its bytes and AgentCore files it in the blob store; a text file goes up as
 * text, wrapped in a tag naming it.
 */
export const composerAttachments = new CompositeAttachmentAdapter([
  new NamedImageAttachmentAdapter(),
  new SimpleTextAttachmentAdapter(),
]);

/**
 * Binds assistant-ui to AgentCore's AG-UI endpoint for the open thread.
 *
 * `useRemoteThreadListRuntime` calls this once per thread, so the thread a run names is the open
 * one, made on the host on its first run. Its history comes from the thread list's adapters.
 *
 * @param endpoint The route the host mapped the AG-UI endpoint on.
 * @returns The runtime to hand to the thread list.
 */
export function useAgUiThreadRuntime(endpoint: string) {
  const { fetch: signedFetch } = useHubAuth();
  const openThread = useThreadSession();

  const agent = useMemo(
    () => new HttpAgent({ url: endpoint, fetch: runFetch(signedFetch, openThread) }),
    [endpoint, signedFetch, openThread],
  );

  return useAgUiRuntime({ agent, adapters: { attachments: composerAttachments } });
}
