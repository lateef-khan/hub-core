import type { FetchLike } from "@/shared/types/fetch-like.type";

import { TimeZoneHeader } from "./run-request.constant";
import type { RunBody } from "./types/run-body.type";
import { shapeRun } from "./utils/shape-run.util";

/**
 * How one AG-UI run leaves the browser for AgentCore.
 *
 * `@ag-ui/client`'s `HttpAgent` posts the whole thread as a `RunAgentInput`. AgentCore's endpoint
 * reads only the newest user message (it holds the rest itself), names the thread from the
 * `threadId` the host minted, and reads where the turn hangs from `forwardedProps.agentcore`. The
 * agent knows none of that, so the fetch it is given puts it on the body as it leaves.
 */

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
