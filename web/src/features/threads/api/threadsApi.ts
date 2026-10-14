import type { Words } from "@/lib/agui/words";
import {
  createThread,
  deleteThread,
  getThread,
  listThreads,
  ThreadsPath,
  updateThread,
  type ThreadCreated,
  type ThreadPage,
  type ThreadStatus,
  type ThreadSummary,
} from "@/api/hubApi";
import type { FetchLike } from "@/lib/apiClient";

/**
 * Everything the browser asks the host about threads, with no assistant-ui in sight.
 *
 * The requests themselves live in `src/api/hubApi.ts`, so a URL built wrong or a cursor left
 * unescaped is not a thing that can happen here. What is left is the one job that file does not
 * do: reading a text stream a piece at a time.
 */

export { ThreadsPath };
export type { FetchLike, ThreadStatus };

/** One thread, exactly as the host writes it. */
export type WireThread = ThreadSummary;

/** One page of the caller's threads. */
export type WireThreadPage = ThreadPage;

/** What a thread's creation answers with. */
export type WireThreadCreated = ThreadCreated;

/** Every question the browser asks about threads. */
export type ThreadsApi = {
  list(after?: string): Promise<WireThreadPage>;
  create(): Promise<WireThreadCreated>;
  fetch(remoteId: string): Promise<WireThread>;
  patch(remoteId: string, body: Record<string, unknown>): Promise<void>;
  remove(remoteId: string): Promise<void>;
  /** Asks the host to name a thread from words the browser holds, reading it back as it is written. */
  title(remoteId: string, messages: readonly Words[]): AsyncIterable<string>;
};

/**
 * Binds the thread routes to one way of sending a request.
 *
 * @param send How a request reaches the host: the signed-in fetch, or a test's stand-in.
 * @returns The api the adapter runs on.
 */
export function createThreadsApi(send: FetchLike): ThreadsApi {
  return {
    list: (after) => listThreads(send, after),
    create: () => createThread(send),
    fetch: (remoteId) => getThread(send, remoteId),
    patch: (remoteId, body) => updateThread(send, remoteId, body),
    remove: (remoteId) => deleteThread(send, remoteId),
    title: (remoteId, messages) =>
      pieces(send, `${ThreadsPath}/${encodeURIComponent(remoteId)}/title`, { messages }),
  };
}

/**
 * Reads a streaming answer as text, a piece at a time.
 *
 * Kept apart from `hubApi.ts`: that file parses one whole body and hands back an object, which
 * is the one thing this caller must not do. The route is marked `ExcludeFromDescription` for the
 * same reason, so the generated client that replaces `hubApi.ts` will not carry it either.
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
