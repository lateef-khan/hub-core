import type { ExportedMessageRepository } from "@assistant-ui/react";

/** One page of a conversation's history: the messages, and where the page before them starts. */
export type HistoryPage = {
  repository: ExportedMessageRepository;
  /** The cursor for the page before this one, or `null` when this is already the oldest. */
  nextCursor: string | null;
};
