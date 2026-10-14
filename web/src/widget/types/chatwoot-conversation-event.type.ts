import type { ChatwootStatus } from "./chatwoot-status.type";
import type { ChatwootAgent } from "./chatwoot-agent.type";

/** A conversation as the socket pushes it on `conversation.updated` and `conversation.status_changed`. */
export type ChatwootConversationEvent = {
  readonly id: number;
  readonly status: ChatwootStatus;
  /** The agent bot while the AI has it, a `user` once staff take it, `null` when no one does. */
  readonly meta: { readonly assignee: ChatwootAgent | null };
};
