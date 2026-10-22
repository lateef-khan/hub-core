import type { ThreadMessage } from "@assistant-ui/react";

import { sourceCardsOf } from "@/shared/utils/source-cards.util";
import { turnOf } from "@/shared/utils/turns.util";

import type { AnsweredTurn } from "../types/answered-turn.type";

/** The words in some messages' text parts, in order, read the same however the parts are split between messages. */
function wordsOf(messages: readonly ThreadMessage[]): string {
  return messages
    .flatMap((message) =>
      message.content.flatMap((part) => (part.type === "text" ? [part.text.trim()] : [])),
    )
    .filter(Boolean)
    .join("\n\n");
}

/** A short FNV-1a hash of some words, so two different answers in one turn get different names. */
function hashOf(words: string): string {
  let hash = 0x811c9dc5;
  for (let at = 0; at < words.length; at += 1) {
    hash ^= words.charCodeAt(at);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(36);
}

/**
 * Reads the answer a message ends, with the question it answered and the sources it cited.
 *
 * AgentCore sends one answer as a block of words per `turn-{k}.{n}` message, and the thumbs sit on the last block.
 * The answer is every block of that turn, so the vote names the turn and carries all of its words and sources.
 * A Try again or an edit-and-resend may answer under the same turn, so the name also holds a hash of the words: a new
 * answer starts with no vote and never takes the vote on the one it replaced.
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

  const answer = wordsOf(blocks);

  return {
    answerId: `${turn ?? messageId}-${hashOf(answer)}`,
    question: asked ? wordsOf([asked]) : "",
    answer,
    sources: [...cited.values()],
  };
}
