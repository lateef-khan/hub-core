import { HostRefusedError } from "@/shared/api-client";
import type { FetchLike } from "@/shared/types/fetch-like.type";
import type { HistoryPage } from "@/shared/types/history-page.type";

import { ThreadRoutes } from "./turns.constant";
import type { WireTurnsPage } from "./types/wire-turns-page.type";
import { pageOfTurns } from "./utils/turns.util";

/**
 * A thread's older turns, read from AgentCore's AG-UI history route.
 *
 * `GET /agui/threads/{threadId}/turns` answers the newest `limit` turns (30 when unnamed, at most
 * 100), or with `before` the page just older than a cursor an earlier page answered. Each message
 * is already shaped the way assistant-ui holds it; what is left here is chaining them into one
 * branch and giving them the fields the route leaves out.
 */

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
