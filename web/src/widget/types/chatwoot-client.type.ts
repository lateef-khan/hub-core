import type { ChatwootContact } from "./chatwoot-contact.type.ts";
import type { ChatwootConversation } from "./chatwoot-conversation.type.ts";
import type { ChatwootMessage } from "./chatwoot-message.type.ts";

/** Every call the widget makes to the Client API, for one visitor. */
export type ChatwootClient = {
  /** Makes the visitor's contact, or finds it when the key already has one. */
  contact(): Promise<ChatwootContact>;
  /** Every conversation this visitor's key made. */
  conversations(): Promise<ChatwootConversation[]>;
  /** Makes a conversation. With the agent bot on the inbox, it starts `pending`. */
  createConversation(): Promise<ChatwootConversation>;
  /** Posts the visitor's words, and answers the message Chatwoot made of them. */
  post(conversationId: number, content: string): Promise<ChatwootMessage>;
  /**
   * The newest {@link ChatwootPageSize} messages, oldest first. With `before`, the page just
   * older than that message id.
   */
  messages(conversationId: number, before?: number): Promise<ChatwootMessage[]>;
  /** Tells staff the visitor started or stopped typing. */
  typing(conversationId: number, on: boolean): Promise<void>;
};
