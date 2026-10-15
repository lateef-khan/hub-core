import type { RemoteThreadListAdapter } from "@assistant-ui/react";

import type { WireThread } from "../types/wire-thread.type.ts";

/**
 * One thread as assistant-ui holds it.
 *
 * Read off the adapter rather than imported. `RemoteThreadMetadata` is exported by
 * `@assistant-ui/core` and not by `@assistant-ui/react`, and a type derived from the contract we
 * are implementing cannot drift from it.
 */
type ThreadMetadata = Awaited<ReturnType<RemoteThreadListAdapter["fetch"]>>;

/**
 * Reads one thread the way assistant-ui holds it.
 *
 * Every optional field is omitted rather than sent as `null`. assistant-ui reads a present
 * `nextCursor` as "there is another page" whatever its value, so a `null` passed straight through
 * asks the host for the next page forever.
 */
export function threadOf(thread: WireThread): ThreadMetadata {
  return {
    remoteId: thread.remoteId,
    status: thread.status,
    ...(thread.externalId ? { externalId: thread.externalId } : {}),
    ...(thread.title ? { title: thread.title } : {}),
    ...(thread.lastMessageAt ? { lastMessageAt: new Date(thread.lastMessageAt) } : {}),
    ...(thread.custom ? { custom: thread.custom } : {}),
  };
}
