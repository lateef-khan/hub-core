import { useQuery } from "@tanstack/react-query";

import type { AnswerVote } from "../types/answer-vote.type";
import type { FeedbackApi } from "../types/feedback-api.type";
import { voteOf } from "../utils/feedback-body.util";
import { votesKey, type Votes } from "../utils/votes-key.util";

/**
 * The signed-in Person's vote on one answer, read from the votes they gave in the thread.
 *
 * @param api Where the votes are read from.
 * @param threadId The open thread's id on the host, or `undefined` while it has none.
 * @param answerId What a vote names the answer by.
 * @returns The vote, or `undefined` for none.
 */
export function useAnswerVote(
  api: FeedbackApi,
  threadId: string | undefined,
  answerId: string,
): AnswerVote | undefined {
  const { data: votes } = useQuery({
    queryKey: votesKey(threadId),
    enabled: threadId !== undefined,
    staleTime: Infinity,
    retry: false,
    queryFn: async (): Promise<Votes> =>
      Object.fromEntries((await api.list(threadId!)).map((v) => [v.messageId, voteOf(v)])),
  });

  return votes?.[answerId];
}
