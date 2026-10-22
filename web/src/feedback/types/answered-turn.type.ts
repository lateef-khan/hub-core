import type { FeedbackSource } from "@/api/types.gen";

/** One answer, with the question it answered and what it cited. */
export type AnsweredTurn = {
  /** What the vote names the answer by: the turn's id (or the message's own when it is not a turn) and a hash of its words. */
  answerId: string;
  question: string;
  answer: string;
  sources: FeedbackSource[];
};
