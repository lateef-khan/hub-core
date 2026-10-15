import type { HubAppId } from "../types/hub-app-id.type";

/**
 * Messages carried by `postMessage` between the Hub page and the frames it holds — the Desk and the
 * Linked apps — and the sign-in page when it runs framed inside the Hub instead of at the top level.
 */
type HubMessage =
  { type: "hub:needs-sign-in"; app: HubAppId } | { type: "hub:signed-out"; app: HubAppId };

const APP_ID = /^[a-z][a-z0-9-]*$/;

/**
 * Whether `value` is shaped like an app id, such as `desk` or `erp`. Whether the Launcher has a
 * tile for it is the Launcher's own check.
 */
export function isHubAppId(value: unknown): value is HubAppId {
  return typeof value === "string" && APP_ID.test(value);
}

/** Narrows a `message` event's `data` to a `HubMessage`, since it may be anything a frame sends. */
export function isHubMessage(data: unknown): data is HubMessage {
  if (typeof data !== "object" || data === null) return false;
  const { type } = data as { type?: unknown };

  if (type === "hub:needs-sign-in" || type === "hub:signed-out") {
    return isHubAppId((data as { app?: unknown }).app);
  }
  return false;
}
