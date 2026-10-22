import { useAui, useAuiState } from "@assistant-ui/react";
import { useCallback } from "react";

import { useFeedback } from "../feedback-context";
import { useAnswerVote } from "../hooks/use-answer-vote";
import { answerOf } from "../utils/answer-of.util";

import { AnswerFeedback } from "./answer-feedback";

/**
 * The thumbs for the answer the open message ends, drawn only where the host keeps votes.
 *
 * Put it in the answer's action bar, which sits on the last block of the turn.
 */
export function MessageFeedback() {
  const feedback = useFeedback();

  return feedback ? <Connected {...feedback} /> : null;
}

type Feedback = NonNullable<ReturnType<typeof useFeedback>>;

function Connected(feedback: Feedback) {
  const messageId = useAuiState((s) => s.message.id);
  const answerId = useAuiState((s) => answerOf(s.thread.messages, messageId)?.answerId);

  return answerId ? <Thumbs {...feedback} messageId={messageId} answerId={answerId} /> : null;
}

function Thumbs({
  api,
  settings,
  messageId,
  answerId,
}: Feedback & { messageId: string; answerId: string }) {
  const aui = useAui();
  const threadId = useAuiState((s) => s.threadListItem.remoteId);

  // Read the whole answer only when a vote is sent.
  const read = useCallback(
    () => answerOf(aui.thread().getState().messages, messageId),
    [aui, messageId],
  );

  const { vote, failed, set } = useAnswerVote({
    api,
    settings,
    threadId,
    answerId,
    read,
  });

  return (
    <AnswerFeedback
      vote={vote}
      noteMaxLength={settings.noteMaxLength}
      failed={failed}
      onRate={(rating) => set({ rating, reasons: [], note: "" })}
      onDetails={(reasons, note) => set({ rating: "down", reasons, note })}
      onClear={() => set(null)}
    />
  );
}
