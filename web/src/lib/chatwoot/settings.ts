import { getWidgetSettings, type WidgetSettings } from "@/api/hubApi";
import type { FetchLike } from "@/lib/apiClient";

/** Where Chatwoot is and which inbox the widget speaks to. The host sends them; nothing here is secret. */
export type ChatwootSettings = WidgetSettings;

/**
 * Asks the host where Chatwoot is. The host answers 503 when it has no Chatwoot set up, and that
 * throws `HostRefusedError`.
 *
 * @param send How a request reaches the host. The widget's `visitorFetch`, never the signed-in one.
 * @returns The settings every other call in this module needs.
 */
export function loadChatwootSettings(send: FetchLike): Promise<ChatwootSettings> {
  return getWidgetSettings(send);
}
