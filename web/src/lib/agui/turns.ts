import type { ExportedMessageRepository, ThreadMessage } from "@assistant-ui/react";

import { HostRefusedError, type FetchLike } from "@/lib/apiClient";
import type { HistoryPage } from "@/lib/history";

/**
 * A thread's older turns, read from AgentCore's AG-UI history route.
 *
 * `GET /agui/threads/{threadId}/turns` answers the newest `limit` turns (30 when unnamed, at most
 * 100), or with `before` the page just older than a cursor an earlier page answered. Each message
 * is already shaped the way assistant-ui holds it; what is left here is chaining them into one
 * branch and giving them the fields the route leaves out.
 */

/** Where AgentCore maps a thread's routes. */
export const ThreadRoutes = "/agui/threads";

/** One message as the route spells it. */
export type WireTurnMessage = {
  readonly id: string;
  readonly role: "user" | "assistant";
  readonly content: readonly Record<string, unknown>[];
  readonly attachments?: readonly Record<string, unknown>[];
  readonly status?: Record<string, unknown>;
  readonly metadata?: { readonly custom?: Record<string, unknown> };
};

/** One page as the route spells it. */
export type WireTurnsPage = {
  readonly messages: readonly WireTurnMessage[];
  readonly nextCursor: string | null;
};

/**
 * The flag on a message the route gave no time. The route stores none, so the thread draws no
 * day rule above or below it rather than a wrong one.
 */
export const Untimed = "untimed";

/** Whether a message came from the route with no time of its own. */
export function isUntimed(message: Pick<ThreadMessage, "metadata">): boolean {
  return (message.metadata?.custom as Record<string, unknown> | undefined)?.[Untimed] === true;
}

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

/**
 * Reads the newest page of a thread's turns, or with `before` the page just older than it.
 *
 * @param send How the request reaches the host.
 * @param threadId The host's id for the thread.
 * @param before A cursor from an earlier page's `nextCursor`. Omitted for the newest page.
 * @returns The page.
 */
export async function readTurns(
  send: FetchLike,
  threadId: string,
  before?: string,
): Promise<HistoryPage> {
  const query = before ? `?before=${encodeURIComponent(before)}` : "";
  const path = `${ThreadRoutes}/${encodeURIComponent(threadId)}/turns${query}`;

  const response = await send(path, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new HostRefusedError(response.status, path);

  return pageOfTurns((await response.json()) as WireTurnsPage);
}
