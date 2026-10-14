import type { RuntimeAdapters, ThreadHistoryAdapter } from "@assistant-ui/react";
import { useState, useMemo } from "react";

import type { FetchLike } from "@/shared/types/fetch-like.type";
import { readTurns } from "@/shared/read-turns";

import { useAuiRef } from "./use-aui-ref";
import { setInitialOlderCursor } from "../history-cursors.ts";

/**
 * Gives one thread its history, read from AgentCore's AG-UI turns route.
 *
 * @param send How the host is asked.
 * @returns The adapters assistant-ui mounts around the open thread.
 */
export function useServerHistory(send: FetchLike): RuntimeAdapters {
  const auiRef = useAuiRef();

  const [history] = useState<ThreadHistoryAdapter>(() => ({
    async load() {
      const { remoteId } = auiRef.current.threadListItem.getState();

      // A thread the host has never heard of is a thread with no words, not an error. It is the
      // one assistant-ui opens on a fresh tab before anybody has typed.
      if (!remoteId) return { messages: [] };

      const page = await readTurns(send, remoteId);

      // Recorded so `useOlderMessages` — a separate hook, mounted lower in the tree — knows
      // where the page before this one starts, without a second request of its own.
      setInitialOlderCursor(remoteId, page.nextCursor);

      return page.repository;
    },

    async append() {
      // Nothing, deliberately. AgentCore writes the turn to store 1 as it commits.
    },
  }));

  return useMemo(() => ({ history }), [history]);
}
