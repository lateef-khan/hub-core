import { HostRefusedError } from "@/shared/api-client";
import type { FetchLike } from "@/shared/types/fetch-like.type";
import { ThreadRoutes } from "@/shared/turns.constant";

/**
 * The one way the browser turns a file of a thread into something it can fetch.
 *
 * AgentCore mints a link for the signed-in owner (`GET /agui/threads/{id}/files/{name}/link`) and
 * it lives a few minutes, so a link is asked for when a person clicks or a picture is drawn, and
 * never held.
 */

/** A browser refused to open a tab for the click. */
export class PopupBlockedError extends Error {
  constructor() {
    super("the browser blocked the new tab.");
    this.name = "PopupBlockedError";
  }
}

/**
 * Whether a minted link is one the page may load. A storage door serves `https:`; a page served
 * over plain `http:`, which is only ever a local run, may also load a local store's `http:` link.
 */
function loadable(url: string): boolean {
  return (
    url.startsWith("https:") || (window.location.protocol === "http:" && url.startsWith("http:"))
  );
}

/**
 * Asks the host for a fresh link to one file of a thread. Rejects when the host refuses, or answers
 * with a link the page may not load.
 */
export async function fetchThreadFileUrl(
  send: FetchLike,
  remoteId: string,
  name: string,
): Promise<string> {
  const path = `${ThreadRoutes}/${encodeURIComponent(remoteId)}/files/${encodeURIComponent(name)}/link`;
  const response = await send(path, {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new HostRefusedError(response.status, path);

  const { url } = (await response.json()) as { url: string; expiresAt: number | null };
  if (!loadable(url)) {
    throw new Error("the host answered a file link that is not https.");
  }

  return url;
}

/**
 * Opens a file of a thread in a new tab, which is a download for types the store serves as an
 * attachment. Always mints a link of its own: one held for a picture may be nearly spent.
 *
 * The tab is opened before the link is asked for. A browser lets a click open a tab only in the
 * same turn of the event loop, so opening after the request would be blocked as a popup. The
 * blank tab is pointed at the link when it arrives, and closed when the host refuses. When the
 * browser gives no tab the call rejects without asking: sending the page itself to the file would
 * end a turn that is still streaming.
 */
export async function openThreadFile(
  send: FetchLike,
  remoteId: string,
  name: string,
): Promise<void> {
  const tab = window.open("", "_blank");
  if (!tab) throw new PopupBlockedError();

  tab.opener = null;

  try {
    tab.location.href = await fetchThreadFileUrl(send, remoteId, name);
  } catch (error) {
    tab.close();
    throw error;
  }
}
