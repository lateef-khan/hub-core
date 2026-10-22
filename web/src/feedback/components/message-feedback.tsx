import { useAui, useAuiState } from "@assistant-ui/react";
import { useCallback } from "react";

import { useFeedback } from "../feedback-context";
import { useAnswerVote } from "../hooks/use-answer-vote";
import { answerIdOf, answerOf } from "../utils/answer-of.util";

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

function Connected({ api, settings }: NonNullable<ReturnType<typeof useFeedback>>) {
  const aui = useAui();
  const messageId = useAuiState((s) => s.message.id);
  const threadId = useAuiState((s) => s.threadListItem.remoteId);

  // Read when a vote is sent, not on every render: a thread's messages change with every word of a reply.
  const read = useCallback(
    () => answerOf(aui.thread().getState().messages, messageId),
    [aui, messageId],
  );

  const { vote, failed, set } = useAnswerVote({
    api,
    settings,
    threadId,
    answerId: answerIdOf(messageId),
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
