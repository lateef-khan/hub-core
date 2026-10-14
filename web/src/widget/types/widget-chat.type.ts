import type { ChatwootSettings } from "@/widget/types/chatwoot-settings.type";
import type { ChatwootClient } from "@/widget/types/chatwoot-client.type";
import type { ChatwootContact } from "@/widget/types/chatwoot-contact.type";

/**
 * The visitor, as Chatwoot knows them: where Chatwoot is, the Client API bound to the visitor's
 * key, and the contact that key finds or makes (spec section 3).
 */
export type WidgetChat = {
  readonly settings: ChatwootSettings;
  readonly client: ChatwootClient;
  readonly contact: ChatwootContact;
};
