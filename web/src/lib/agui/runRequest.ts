import type { FetchLike } from "@/lib/apiClient";

/**
 * How one AG-UI run leaves the browser for AgentCore.
 *
 * `@ag-ui/client`'s `HttpAgent` posts the whole thread as a `RunAgentInput`. AgentCore's endpoint
 * reads only the newest user message (it holds the rest itself), names the thread from the
 * `threadId` the host minted, and reads where the turn hangs from `forwardedProps.agentcore`. The
 * agent knows none of that, so the fetch it is given puts it on the body as it leaves.
 */

/** The header AgentCore reads the caller's time zone from, so "today" is the caller's today. */
export const TimeZoneHeader = "X-AgentCore-Time-Zone";

/** One AG-UI message, as far as the anchor reads it. */
type WireMessage = { readonly id?: unknown; readonly role?: unknown };

/** The parts of a `RunAgentInput` this module reads or writes. */
type RunBody = {
  threadId?: unknown;
  messages?: WireMessage[];
  resume?: unknown;
  forwardedProps?: Record<string, unknown> | null;
  [key: string]: unknown;
};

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

/** The browser's time zone, or `null` when it names none. */
function browserTimeZone(): string | null {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || null;
  } catch {
    return null;
  }
}

/**
 * The fetch an `HttpAgent` runs on.
 *
 * @param send How the request reaches the host: the signed-in fetch, or the widget's visitor fetch.
 * @param threadId Answers the host's id for the thread, once per run. The signed-in chat creates
 *   the thread here on its first run, since the host mints the id.
 * @param options `headers`: more headers for every run, such as the widget's Chatwoot ids.
 *   `anchored`: whether a run says where it hangs (see {@link shapeRun}); on unless turned off.
 * @returns The fetch to hand to `HttpAgent`.
 */
export function runFetch(
  send: FetchLike,
  threadId: () => Promise<string>,
  options: { readonly headers?: Record<string, string>; readonly anchored?: boolean } = {},
): FetchLike {
  return async (input, init) => {
    const body =
      typeof init?.body === "string"
        ? shapeRun(JSON.parse(init.body) as RunBody, await threadId(), options.anchored ?? true)
        : null;

    const merged = new Headers(init?.headers);
    const timeZone = browserTimeZone();
    if (timeZone) merged.set(TimeZoneHeader, timeZone);
    for (const [name, value] of Object.entries(options.headers ?? {})) merged.set(name, value);

    return send(input, {
      ...init,
      headers: merged,
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
  };
}
