import { useAui } from "@assistant-ui/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, type ReactNode } from "react";

import { useHubApiClient } from "@/auth/hooks/use-hub-api-client";

import { createFeedbackApi } from "../api/feedback-api";
import { FeedbackContext } from "../feedback-context";
import type { FeedbackSink } from "../feedback-sink";
import type { AnswerVote } from "../types/answer-vote.type";
import type { AnsweredTurn } from "../types/answered-turn.type";
import { answerOf } from "../utils/answer-of.util";
import { decodeDetails } from "../utils/feedback-details.util";
import { feedbackBodyOf } from "../utils/feedback-body.util";
import { votesKey, type Votes } from "../utils/votes-key.util";

/** One change to the Person's vote on an answer: a new vote, or `null` to take it back. */
type Change = {
  threadId: string;
  answerId: string;
  vote: AnswerVote | null;
  turn: AnsweredTurn | null;
};

export type FeedbackProviderProps = {
  /** Where the runtime's feedback adapter hands the thumbs a press. */
  sink: FeedbackSink;
  children: ReactNode;
};

/**
 * Turns the thumbs on where the host keeps votes.
 *
 * It asks the host once what a vote may carry. A host with no answer feedback store maps no route, so the answer is a
 * refusal, and the thumbs stay off: a refused or failed ask is the same as "no".
 *
 * Where the thumbs are on, a press reaches assistant-ui's feedback adapter and, through the `sink`, is kept here: the
 * change shows at once and is taken back if the host refuses it, so the thumbs never claim a vote the host does not
 * hold.
 */
export function FeedbackProvider({ sink, children }: FeedbackProviderProps) {
  const client = useHubApiClient();
  const api = useMemo(() => createFeedbackApi(client), [client]);
  const aui = useAui();
  const queryClient = useQueryClient();

  const { data: settings } = useQuery({
    queryKey: ["feedback", "settings"],
    queryFn: () => api.settings(),
    retry: false,
    staleTime: Infinity,
  });

  const change = useMutation({
    mutationFn: async ({ threadId, answerId, vote, turn }: Change) => {
      if (vote === null) return api.clear(threadId, answerId);
      return api.save(threadId, answerId, feedbackBodyOf(vote, turn!, settings!));
    },
    onMutate: async ({ threadId, answerId, vote }) => {
      const key = votesKey(threadId);
      await queryClient.cancelQueries({ queryKey: key });
      const before = queryClient.getQueryData<Votes>(key);
      const next = { ...before };
      if (vote) next[answerId] = vote;
      else delete next[answerId];
      queryClient.setQueryData<Votes>(key, next);
      return { before };
    },
    onError: (_error, { threadId }, context) =>
      queryClient.setQueryData(votesKey(threadId), context?.before),
  });
  const { mutate } = change;

  useEffect(() => {
    if (!settings) return;

    return sink.attach(({ message, type, comment }) => {
      const threadId = aui.threadListItem().getState().remoteId;
      const turn = answerOf(aui.thread().getState().messages, message.id);
      if (!threadId || !turn) return;

      const { reasons, note } = decodeDetails(comment);
      const vote: AnswerVote = { rating: type === "positive" ? "up" : "down", reasons, note };
      mutate({ threadId, answerId: turn.answerId, vote, turn });
    });
  }, [aui, mutate, settings, sink]);

  const value = useMemo(
    () =>
      settings
        ? {
            api,
            settings,
            clear: (threadId: string, answerId: string) =>
              mutate({ threadId, answerId, vote: null, turn: null }),
            failedAnswerId: change.isError ? change.variables.answerId : undefined,
          }
        : null,
    [api, settings, mutate, change.isError, change.variables],
  );

  return <FeedbackContext.Provider value={value}>{children}</FeedbackContext.Provider>;
}
