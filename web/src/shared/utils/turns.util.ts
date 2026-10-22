import type { ThreadMessage, ExportedMessageRepository } from "@assistant-ui/react";

import type { HistoryPage } from "@/shared/types/history-page.type";

import { Untimed } from "../turns.constant";
import type { WireTurnMessage } from "../types/wire-turn-message.type";
import type { WireTurnsPage } from "../types/wire-turns-page.type";

/** Whether a message came from the route with no time of its own. */
export function isUntimed(message: Pick<ThreadMessage, "metadata">): boolean {
  return (message.metadata?.custom as Record<string, unknown> | undefined)?.[Untimed] === true;
}

/** The `turn-{k}` an AG-UI block id (`turn-{k}.{n}`) belongs to, or `null` for any other message. */
export const turnOf = (id: string) => /^(turn-\d+)\.\d+$/.exec(id)?.[1] ?? null;

/** One route message as assistant-ui holds it. */
function messageOf(wire: WireTurnMessage): ThreadMessage {
  const shared = {
    id: wire.id,
    createdAt: new Date(0),
    content: wire.content,
  };

  if (wire.role === "user") {
    return {
      ...shared,
      role: "user",
      attachments: wire.attachments ?? [],
      metadata: { custom: { [Untimed]: true } },
    } as unknown as ThreadMessage;
  }

  return {
    ...shared,
    role: "assistant",
    status: wire.status ?? { type: "complete", reason: "unknown" },
    metadata: {
      unstable_state: null,
      unstable_annotations: [],
      unstable_data: [],
      steps: [],
      custom: { ...wire.metadata?.custom, [Untimed]: true },
    },
  } as unknown as ThreadMessage;
}

/**
 * Reads one page as the route sent it: each message hangs off the one before it, so the page is
 * one branch, oldest first, with its newest message as the head.
 *
 * @param page The body the route answered.
 * @returns The page, and the cursor for the page before it (`null` at the thread's start).
 */
export function pageOfTurns(page: WireTurnsPage): HistoryPage {
  const messages = page.messages.map(messageOf);

  const repository: ExportedMessageRepository = {
    ...(messages.length > 0 ? { headId: messages.at(-1)!.id } : {}),
    messages: messages.map((message, at) => ({
      parentId: at === 0 ? null : messages[at - 1]!.id,
      message,
    })),
  };

  return { repository, nextCursor: page.nextCursor ?? null };
}
