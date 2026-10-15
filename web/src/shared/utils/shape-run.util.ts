import type { WireMessage } from "../types/wire-message.type";
import type { RunBody } from "../types/run-body.type";

/**
 * Where the turn hangs, as AgentCore reads it: `message_id` is the newest user message, and
 * `parent_id` the message before it, `null` at the start of the thread. A parent the host does not
 * know runs as a plain new turn; a known one withdraws everything after it, which is what an edit
 * or a regenerate asks for.
 */
function anchorOf(
  messages: readonly WireMessage[],
): { message_id: string; parent_id: string | null } | null {
  const lastFirst = [...messages].reverse();
  const at = lastFirst.findIndex((message) => message.role === "user");
  const user = lastFirst[at];
  if (user === undefined || typeof user.id !== "string") return null;

  const parent = lastFirst
    .slice(at + 1)
    .find((message) => message.role === "user" || message.role === "assistant");

  return {
    message_id: user.id,
    parent_id: typeof parent?.id === "string" ? parent.id : null,
  };
}

/**
 * Shapes one run's body for AgentCore.
 *
 * - `threadId` is the host's id for the thread.
 * - A run that sends words carries the anchor. A run that answers an approval (`resume`) carries
 *   none: AgentCore ignores one there.
 * - Only the last message travels. AgentCore reads nothing older, and every older message would
 *   carry its pictures again as base64 on every turn.
 *
 * @param body The body `HttpAgent` built.
 * @param threadId The host's id for the thread.
 * @param anchored Whether the run says where it hangs. A caller that holds only its newest message,
 *   such as the widget, says nothing: a `parent_id` of `null` would withdraw the whole thread.
 * @returns The body to send.
 */
export function shapeRun(body: RunBody, threadId: string, anchored = true): RunBody {
  const messages = Array.isArray(body.messages) ? body.messages : [];
  const anchor = anchored && body.resume === undefined ? anchorOf(messages) : null;

  return {
    ...body,
    threadId,
    messages: messages.slice(-1),
    ...(anchor ? { forwardedProps: { ...(body.forwardedProps ?? {}), agentcore: anchor } } : {}),
  };
}
