import type { Words } from "@/shared/types/words.type";
import type { ThreadCreated, ThreadPage } from "@/api/types.gen";

import type { WireThread } from "./wire-thread.type";

/** One page of the caller's threads. */
type WireThreadPage = ThreadPage;

/** What a thread's creation answers with. */
type WireThreadCreated = ThreadCreated;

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
