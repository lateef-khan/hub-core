import { useAuiState } from "@assistant-ui/react";

import { useFeedback, type FeedbackContextValue } from "../feedback-context";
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

function Connected(feedback: FeedbackContextValue) {
  const messageId = useAuiState((s) => s.message.id);
  const answerId = useAuiState((s) => answerOf(s.thread.messages, messageId)?.answerId);

  return answerId ? <Thumbs {...feedback} answerId={answerId} /> : null;
}

function Thumbs({
  api,
  settings,
  clear,
  failedAnswerId,
  answerId,
}: FeedbackContextValue & { answerId: string }) {
  const threadId = useAuiState((s) => s.threadListItem.remoteId);
  const vote = useAnswerVote(api, threadId, answerId);

  return (
    <AnswerFeedback
      vote={vote}
      noteMaxLength={settings.noteMaxLength}
      failed={failedAnswerId === answerId}
      onClear={() => {
        if (threadId) clear(threadId, answerId);
      }}
    />
  );
}
