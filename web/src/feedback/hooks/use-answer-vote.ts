import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { FeedbackSettings } from "@/api/types.gen";

import type { AnswerVote } from "../types/answer-vote.type";
import type { AnsweredTurn } from "../types/answered-turn.type";
import type { FeedbackApi } from "../types/feedback-api.type";
import { feedbackBodyOf, voteOf } from "../utils/feedback-body.util";

/** The Person's votes in one thread, by the id of the answer they voted on. */
type Votes = Record<string, AnswerVote>;

export type UseAnswerVoteOptions = {
  api: FeedbackApi;
  settings: FeedbackSettings;
  /** The open thread's id on the host, or `undefined` while it has none. */
  threadId: string | undefined;
  /** What the vote names the answer by. */
  answerId: string;
  /** Reads the answer at the moment of a vote, so a streaming reply is never read half done. */
  read: () => AnsweredTurn | null;
};

/**
 * The signed-in Person's vote on one answer, and the ways to change it.
 *
 * A change shows at once and is taken back if the host refuses it, so the thumbs never claim a vote the host does not
 * hold.
 *
 * @returns The vote (`undefined` for none), whether the last change was refused, and the changes.
 */
export function useAnswerVote({ api, settings, threadId, answerId, read }: UseAnswerVoteOptions) {
  const queryClient = useQueryClient();
  const key = ["feedback", "votes", threadId] as const;

  const { data: votes } = useQuery({
    queryKey: key,
    enabled: threadId !== undefined,
    staleTime: Infinity,
    retry: false,
    queryFn: async (): Promise<Votes> =>
      Object.fromEntries((await api.list(threadId!)).map((v) => [v.messageId, voteOf(v)])),
  });

  const change = useMutation({
    mutationFn: async (vote: AnswerVote | null) => {
      if (vote === null) return api.clear(threadId!, answerId);

      const turn = read();
      if (turn === null) throw new Error("the answer is no longer in the thread.");

      return api.save(threadId!, answerId, feedbackBodyOf(vote, turn, settings));
    },
    onMutate: async (vote) => {
      await queryClient.cancelQueries({ queryKey: key });
      const before = queryClient.getQueryData<Votes>(key);
      const next = { ...before };
      if (vote) next[answerId] = vote;
      else delete next[answerId];
      queryClient.setQueryData<Votes>(key, next);
      return { before };
    },
    onError: (_error, _change, context) => queryClient.setQueryData(key, context?.before),
  });

  const set = (vote: AnswerVote | null) => {
    if (threadId !== undefined) change.mutate(vote);
  };

  return {
    vote: votes?.[answerId],
    failed: change.isError,
    set,
  };
}
