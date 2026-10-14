import type { ChatwootConversation } from "@/widget/types/chatwoot-conversation.type";

/** The Hub's name for a Chatwoot conversation. */
export function hubConversationId(conversation: ChatwootConversation): string {
  return `cw_${conversation.uuid}`;
}
