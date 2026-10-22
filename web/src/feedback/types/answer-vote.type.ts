/** What the signed-in Person voted on one answer. */
export type AnswerVote = {
  rating: "up" | "down";
  /** What they picked as wrong. */
  reasons: readonly string[];
  /** What they wrote. */
  note: string;
};
