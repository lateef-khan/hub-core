import type { ThreadMessage } from "@assistant-ui/react";

import { sourceCardsOf } from "@/shared/utils/source-cards.util";
import { turnOf } from "@/shared/utils/turns.util";

import type { AnsweredTurn } from "../types/answered-turn.type";

/** The words in a message's parts, in order. */
function wordsOf(message: ThreadMessage): string {
  return message.content
    .flatMap((part) => (part.type === "text" ? [part.text] : []))
    .join("\n\n")
    .trim();
}

/** What a vote names the answer a message ends by: its turn, or the message's own id when it is not a turn's block. */
export const answerIdOf = (messageId: string) => turnOf(messageId) ?? messageId;

/**
 * Reads the answer a message ends, with the question it answered and the sources it cited.
 *
 * AgentCore sends one answer as a block of words per `turn-{k}.{n}` message, and the thumbs sit on the last block.
 * The answer is every block of that turn, so the vote names the turn and carries all of its words and sources.
 * The question is the newest thing the Person said before the turn began.
 *
 * @param messages The open thread's messages, oldest first.
 * @param messageId The id of the answer's last message.
 * @returns The answer, or `null` when the thread holds no such message.
 */
export function answerOf(
  messages: readonly ThreadMessage[],
  messageId: string,
): AnsweredTurn | null {
  const end = messages.findIndex((message) => message.id === messageId);
  if (end < 0) return null;

  const turn = turnOf(messageId);
  let start = end;
  while (
    turn !== null &&
    start > 0 &&
    messages[start - 1]!.role === "assistant" &&
    turnOf(messages[start - 1]!.id) === turn
  ) {
    start -= 1;
  }

  const blocks = messages.slice(start, end + 1);
  const asked = messages
    .slice(0, start)
    .reverse()
    .find((message) => message.role === "user");

  const cited = new Map<string, { title: string; locator: string | null }>();
  for (const card of blocks.flatMap((block) => sourceCardsOf(block.content))) {
    if (!cited.has(card.id))
      cited.set(card.id, { title: card.title, locator: card.domain || null });
  }

  return {
    answerId: answerIdOf(messageId),
    question: asked ? wordsOf(asked) : "",
    answer: blocks.map(wordsOf).filter(Boolean).join("\n\n"),
    sources: [...cited.values()],
  };
}
