import { createThread, deleteThread, getThread, listThreads, updateThread } from "@/api/sdk.gen";
import { createApiClient } from "@/shared/api-client";
import type { FetchLike } from "@/shared/types/fetch-like.type";

import { ThreadsPath } from "../threads-api.constant";
import type { ThreadsApi } from "../types/threads-api.type";

/**
 * Everything the browser asks the host about threads, with no assistant-ui in sight.
 *
 * The requests themselves are generated: `src/api/` is written by `openapi-ts` from the document
 * the host emits, so a URL built wrong or a cursor left unescaped is not a thing that can happen
 * here. What is left is the one job a generated client cannot do: reading a text stream a piece at
 * a time.
 */

/**
 * Binds the thread routes to one way of sending a request.
 *
 * @param send How a request reaches the host: the signed-in fetch, or a test's stand-in.
 * @returns The api the adapter runs on.
 */
export function createThreadsApi(send: FetchLike): ThreadsApi {
  const client = createApiClient(send);

  return {
    list: async (after) =>
      (
        await listThreads({
          client,
          throwOnError: true,
          ...(after ? { query: { after } } : {}),
        })
      ).data,

    create: async () => (await createThread({ client, throwOnError: true })).data,

    fetch: async (remoteId) =>
      (await getThread({ client, throwOnError: true, path: { remoteId } })).data,

    patch: async (remoteId, body) => {
      await updateThread({ client, throwOnError: true, path: { remoteId }, body });
    },

    remove: async (remoteId) => {
      await deleteThread({ client, throwOnError: true, path: { remoteId } });
    },

    title: (remoteId, messages) =>
      pieces(send, `${ThreadsPath}/${encodeURIComponent(remoteId)}/title`, { messages }),
  };
}

/**
 * Reads a streaming answer as text, a piece at a time.
 *
 * Hand-written, and the reason is in the document rather than here: this route is marked
 * `ExcludeFromDescription`, because a generated call parses one whole body and hands back an
 * object, which is the one thing this caller must not do.
 *
 * `TextDecoder` rather than `TextDecoderStream`: the second is absent from the test environment,
 * and `stream: true` on the first is what keeps a character split across two chunks whole. The
 * final `decode()` with no argument flushes whatever half-character was left over.
 */
async function* pieces(send: FetchLike, url: string, body: unknown): AsyncGenerator<string> {
  const response = await send(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    throw new Error(`the host answered ${response.status} for ${url}.`);
  }

  if (!response.body) return;

  const reader = response.body.getReader();
  const decoder = new TextDecoder();

  try {
    for (;;) {
      const { done, value } = await reader.read();

      if (done) break;

      const piece = decoder.decode(value, { stream: true });

      if (piece) yield piece;
    }
  } finally {
    reader.releaseLock();
  }

  const rest = decoder.decode();

  if (rest) yield rest;
}
