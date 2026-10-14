import { staffName } from "@/widget/utils/staff-name.util";
import type { ChatwootAgent } from "@/widget/types/chatwoot-agent.type";
import type { ChatwootConversationEvent } from "@/widget/types/chatwoot-conversation-event.type";
import type { ChatwootPresence } from "@/widget/types/chatwoot-presence.type";
import type { ChatwootStatus } from "@/widget/types/chatwoot-status.type";

import type { HandoffStatus } from "../types/handoff-status.type";
import type { Desk } from "../types/desk.type";

/**
 * Where the visitor's chat stands, read from Chatwoot's status and assignee.
 *
 * Chatwoot sends the visitor none of its activity messages, so the widget draws "Dana joined" and
 * "the chat was closed" itself, from the same pushes that move the desk.
 */

/** The member of staff an assignee names, or `null` for the agent bot and for no one. */
export function personOf(assignee: ChatwootAgent | null): string | null {
  return staffName(assignee);
}

/** Reads Chatwoot's status the way the visitor is told it. `open` is a person's, or waited for. */
export function handoffStatus(status: ChatwootStatus, person: string | null): HandoffStatus {
  if (status === "resolved") return "done";
  if (status === "pending") return "bot";
  return person === null ? "waiting" : "human";
}

/**
 * Moves the desk the way a conversation push says, and names the line to draw for it.
 *
 * A join is an `open` chat whose assignee turns into a member of staff the desk did not have. A
 * close is the move into `resolved`. Chatwoot pushes both `conversation.status_changed` and
 * `conversation.updated` for one change, so a line is drawn only for a change the desk has not
 * seen.
 *
 * @param held The desk as it stands, with the status Chatwoot last gave.
 * @param event The push.
 * @returns The new desk, and the line to draw, if any.
 */
export function moved(
  held: Desk,
  event: ChatwootConversationEvent,
): { desk: Desk; note: string | null } {
  const person = personOf(event.meta.assignee) ?? held.assigneeName;
  const desk: Desk = {
    ...held,
    chatwoot: event.status,
    assigneeName: person,
    status: handoffStatus(event.status, person),
  };

  if (event.status === "resolved" && held.chatwoot !== "resolved")
    return { desk, note: "The chat was closed." };

  const joined = personOf(event.meta.assignee);
  if (event.status === "open" && joined !== null && joined !== held.assigneeName)
    return { desk, note: `${joined} joined the chat.` };

  return { desk, note: null };
}

/** Whether any member of staff is reachable, as a presence push says. */
export function staffOnline(presence: ChatwootPresence): boolean {
  return Object.values(presence.users).some((status) => status === "online");
}
