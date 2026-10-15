import type { ChatwootSettings } from "../types/chatwoot-settings.type.ts";

/** The socket's address: the base URL's `/cable`, over `ws` or `wss`. */
export function cableUrl(settings: ChatwootSettings): string {
  const url = new URL("/cable", settings.chatwootBaseUrl);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}
