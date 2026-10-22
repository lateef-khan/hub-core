import type { FeedbackBody, FeedbackSettings, FeedbackVote } from "@/api/types.gen";

/** Everything the browser asks the host about the thumbs under an answer. */
export type FeedbackApi = {
  /** What a vote may carry. It is refused (404) by a host that keeps no votes. */
  settings(): Promise<FeedbackSettings>;
  /** The votes the signed-in Person gave in one thread. */
  list(threadId: string): Promise<FeedbackVote[]>;
  /** Keeps a vote on one answer, in place of the one before. */
  save(threadId: string, messageId: string, body: FeedbackBody): Promise<void>;
  /** Takes the Person's vote on one answer back. */
  clear(threadId: string, messageId: string): Promise<void>;
};
