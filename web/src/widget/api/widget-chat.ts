import type { FetchLike } from "@/shared/types/fetch-like.type";
import { createChatwootClient } from "@/widget/api/chatwoot-client";
import { loadChatwootSettings } from "@/widget/api/chatwoot-settings";

import type { WidgetChat } from "../types/widget-chat.type";

/**
 * Starts the visitor's Chatwoot side once, on the first ask. A start that fails is tried again on
 * the next ask.
 *
 * @param send How a request reaches the host, for the settings. The widget's `visitorFetch`.
 * @param visitorKey The visitor's key, which is the contact's `source_id`.
 * @returns How to get the started chat.
 */
export function connectWidgetChat(send: FetchLike, visitorKey: string): () => Promise<WidgetChat> {
  let started: Promise<WidgetChat> | null = null;

  const start = async (): Promise<WidgetChat> => {
    const settings = await loadChatwootSettings(send);
    const client = createChatwootClient(settings, visitorKey);
    return { settings, client, contact: await client.contact() };
  };

  return () => {
    started ??= start().catch((error: unknown) => {
      started = null;
      throw error;
    });
    return started;
  };
}
