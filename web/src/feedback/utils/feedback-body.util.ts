import type { FeedbackBody, FeedbackSettings } from "@/api/types.gen";

import type { AnsweredTurn } from "../types/answered-turn.type";
import type { AnswerVote } from "../types/answer-vote.type";

/**
 * Builds the vote the host takes, keeping what it carries inside the limits the host gave.
 *
 * @param vote What the Person chose.
 * @param turn The answer they chose it on.
 * @param limits What the host accepts.
 * @returns The body of the request.
 */
export function feedbackBodyOf(
  vote: Pick<AnswerVote, "rating"> & Partial<Pick<AnswerVote, "reasons" | "note">>,
  turn: AnsweredTurn,
  limits: FeedbackSettings,
): FeedbackBody {
  const note = (vote.note ?? "").trim().slice(0, limits.noteMaxLength);

  return {
    rating: vote.rating,
    reasons: (vote.reasons ?? [])
      .slice(0, limits.maxReasons)
      .map((r) => r.slice(0, limits.reasonMaxLength)),
    note: note || null,
    question: turn.question.slice(0, limits.questionMaxLength),
    answer: turn.answer.slice(0, limits.answerMaxLength),
    sources: turn.sources.slice(0, limits.maxSources).map((source) => ({
      title: source.title.slice(0, limits.sourceTextMaxLength),
      locator: source.locator?.slice(0, limits.sourceTextMaxLength) ?? null,
    })),
  };
}

/** Reads a vote the host sent back. */
export function voteOf(wire: {
  rating: string;
  reasons: readonly string[];
  note: string | null;
}): AnswerVote {
  return {
    rating: wire.rating === "up" ? "up" : "down",
    reasons: wire.reasons,
    note: wire.note ?? "",
  };
}
