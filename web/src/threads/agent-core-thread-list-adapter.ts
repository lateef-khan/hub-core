import { createAssistantStream } from "assistant-stream";
import type { RemoteThreadListAdapter } from "@assistant-ui/react";

import { useHubAuth } from "@/auth/hub-auth-provider";
import type { FetchLike } from "@/shared/types/fetch-like.type";
import { wordsOf } from "@/shared/utils/words.util";

import type { ThreadsApi } from "./types/threads-api.type.ts";
import { threadOf } from "./utils/thread-of.util";
import { useServerHistory } from "./hooks/use-server-history";

/**
 * The thread list, kept by the host.
 *
 * The host's routes were shaped to assistant-ui's own vocabulary — `remoteId`, `status`,
 * `externalId`, `lastMessageAt`, `custom` — so almost everything here is a rename and a fetch. What
 * is worth reading is the three places the two sides do *not* line up:
 *
 * 1. `initialize` is handed an id assistant-ui made up locally. It is thrown away. The host mints
 *    the call id, because a browser that chose it could choose one somebody else could predict.
 * 2. `append` on the history adapter does nothing. AgentCore writes every message to store 1 as the
 *    turn commits, so a browser that also posted them would store the conversation twice.
 * 3. `generateTitle` sends the words up rather than naming the thread here. The host has the model
 *    and writes the name straight to the thread's row, so this stream is only how the sidebar shows
 *    it without a reload.
 *
 * The widget uses none of this. Nobody behind it is signed in, so it has no thread list at all —
 * one bubble, one conversation, gone when the frame closes.
 */

/**
 * Binds assistant-ui's thread list to the host's.
 *
 * @param api How the host is asked about threads. Built over a fetch that reads the current
 * signed-in one when called, because this adapter outlives any one render.
 * @param send How a thread's turns are read. Defaults to the signed-in fetch from `useHubAuth`.
 * @returns The adapter to hand to `useRemoteThreadListRuntime`.
 */
export function createAgentCoreThreadListAdapter(
  api: ThreadsApi,
  send?: FetchLike,
): RemoteThreadListAdapter {
  return {
    unstable_useAdapters: function useAgentCoreThreadAdapters() {
      const auth = useHubAuth();

      return useServerHistory(send ?? auth.fetch);
    },

    async list(params) {
      const page = await api.list(params?.after);

      return {
        threads: page.threads.map(threadOf),
        ...(page.nextCursor ? { nextCursor: page.nextCursor } : {}),
      };
    },

    async initialize() {
      const made = await api.create();

      return {
        remoteId: made.remoteId,
        ...(made.externalId ? { externalId: made.externalId } : {}),
      };
    },

    async fetch(remoteId) {
      return threadOf(await api.fetch(remoteId));
    },

    async rename(remoteId, newTitle) {
      await api.patch(remoteId, { title: newTitle });
    },

    async updateCustom(remoteId, custom) {
      // An explicit null, because an omitted key means "leave it alone" to the host and this call
      // means the opposite.
      await api.patch(remoteId, { custom: custom ?? null });
    },

    async archive(remoteId) {
      await api.patch(remoteId, { status: "archived" });
    },

    async unarchive(remoteId) {
      await api.patch(remoteId, { status: "regular" });
    },

    async delete(remoteId) {
      await api.remove(remoteId);
    },

    async generateTitle(remoteId, messages) {
      // The words go up with the request rather than being looked up by the host. AgentCore writes
      // a turn to store 1 only once it has finished, and assistant-ui asks for a name the moment
      // the first message appears — so a host reading its own store would read an empty call. The
      // browser is the one holding the words at that point, and assistant-ui's own adapters send
      // them the same way.
      return createAssistantStream(async (controller) => {
        for await (const piece of api.title(remoteId, messages.map(wordsOf))) {
          controller.appendText(piece);
        }
      });
    },
  };
}
