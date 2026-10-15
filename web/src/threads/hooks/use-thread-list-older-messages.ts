import { useAuiState } from "@assistant-ui/react";
import { useMemo, useSyncExternalStore } from "react";

import { useHubAuth } from "@/auth/hub-auth-provider";
import type { FetchLike } from "@/shared/types/fetch-like.type";
import { readTurns } from "@/shared/read-turns";
import type { OlderMessagesSource } from "@/shared/types/older-messages-source.type";

import { getInitialOlderCursor, subscribeInitialOlderCursor } from "../history-cursors.ts";

/**
 * The older pages of the open thread, for the signed-in app.
 *
 * The thread list names the open thread, `useServerHistory`'s `load()` records where the page
 * before the newest one starts, and AgentCore's turns route answers the pages; nothing here is more
 * than those three bound together. Merging is left to the loader's default, assistant-ui's own
 * `import()`, because that is where a thread list runtime keeps its messages.
 *
 * @param send How the host is asked. Defaults to the signed-in fetch from `useHubAuth`.
 * @returns The source to hand to `Thread`, or `undefined` before a thread is open.
 */
export function useThreadListOlderMessages(override?: FetchLike): OlderMessagesSource | undefined {
  const auth = useHubAuth();
  const send = override ?? auth.fetch;
  const remoteId = useAuiState((s) => s.threadListItem.remoteId);

  const initialCursor = useSyncExternalStore(subscribeInitialOlderCursor, () =>
    remoteId ? getInitialOlderCursor(remoteId) : undefined,
  );

  return useMemo(
    () =>
      remoteId
        ? {
            id: remoteId,
            initialCursor,
            fetchPage: (before) => readTurns(send, remoteId, before),
          }
        : undefined,
    [remoteId, initialCursor, send],
  );
}
