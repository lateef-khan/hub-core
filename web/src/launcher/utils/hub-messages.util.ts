import type { HubAppId } from "../types/hub-app-id.type";

/**
 * Messages carried by `postMessage` between the Hub page and the frames it holds — the Desk and the
 * Linked apps — and the sign-in page when it runs framed inside the Hub instead of at the top level.
 */
type HubMessage =
  { type: "hub:needs-sign-in"; app: HubAppId } | { type: "hub:signed-out"; app: HubAppId };

/** Whether `value` names one of the tiles the Launcher was given. */
export function isHubAppId(
  value: unknown,
  tiles: readonly { readonly id: string }[],
): value is HubAppId {
  return typeof value === "string" && tiles.some((tile) => tile.id === value);
}

/**
 * Narrows a `message` event's `data` to a `HubMessage` naming one of `tiles`, since it may be
 * anything a frame sends.
 */
export function isHubMessage(
  data: unknown,
  tiles: readonly { readonly id: string }[],
): data is HubMessage {
  if (typeof data !== "object" || data === null) return false;
  const { type } = data as { type?: unknown };

  if (type === "hub:needs-sign-in" || type === "hub:signed-out") {
    return isHubAppId((data as { app?: unknown }).app, tiles);
  }
  return false;
}
