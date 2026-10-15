import type { ExportedMessageRepository } from "@assistant-ui/react";

import type { HistoryPage } from "./history-page.type.ts";

/**
 * Where older pages of one conversation come from, and where they go.
 *
 * The list is drawn the same way for a signed-in thread, the widget's public thread and a
 * handoff on the staff desk, but each keeps its messages somewhere else — assistant-ui's own
 * repository, a store the widget owns, the inbox's query cache — and reaches the host by a
 * different route. The source is the seam: the loader decides *when* to ask for a page, the
 * source says *how*, and *where* the page lands.
 */
export type OlderMessagesSource = {
  /** Names the conversation. Pages fetched under one id are never spliced into another's list. */
  id: string;
  /**
   * The cursor the newest page answered with: where the page before it starts.
   *
   * `undefined` while the newest page has not loaded yet — nothing to scroll up from, so nothing
   * is asked for. `null` once it has loaded and there is no older page.
   */
  initialCursor: string | null | undefined;
  /** Fetches the page before `before`, a cursor this or an earlier page answered with. */
  fetchPage(before: string): Promise<HistoryPage>;
  /**
   * Splices a fetched page in ahead of what is loaded. Defaults to assistant-ui's own
   * `import()`, with {@link mergeOlderPage} relinking the root.
   *
   * Must be idempotent: the loader forgets what it merged when the list unmounts and hands the
   * cached pages over again on the next mount, and a page the store already holds must not be
   * spliced in twice.
   */
  merge?: ((page: ExportedMessageRepository) => void) | undefined;
};
