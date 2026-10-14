import { getWidgetSettings } from "@/api/sdk.gen";
import { createApiClient } from "@/shared/api-client";
import type { FetchLike } from "@/shared/types/fetch-like.type";

import type { ChatwootSettings } from "../types/chatwoot-settings.type";

/**
 * Asks the host where Chatwoot is. The host answers 503 when it has no Chatwoot set up, and that
 * throws `HostRefusedError`.
 *
 * @param send How a request reaches the host. The widget's `visitorFetch`, never the signed-in one.
 * @returns The settings every other call in this module needs.
 */
export async function loadChatwootSettings(send: FetchLike): Promise<ChatwootSettings> {
  const client = createApiClient(send);
  return (await getWidgetSettings({ client, throwOnError: true })).data;
}
