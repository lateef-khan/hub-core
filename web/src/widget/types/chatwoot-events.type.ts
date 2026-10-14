import type { ChatwootMessage } from "./chatwoot-message.type";
import type { ChatwootConversationEvent } from "./chatwoot-conversation-event.type";
import type { ChatwootPresence } from "./chatwoot-presence.type";
import type { ChatwootAgent } from "./chatwoot-agent.type";

/** A member of staff starting or stopping typing. */
type ChatwootTyping = {
  readonly conversation: { readonly id: number };
  readonly user: ChatwootAgent;
  readonly is_private: boolean;
};

/** Every socket event the widget hears, and what each carries. */
export type ChatwootEvents = {
  "message.created": ChatwootMessage;
  "conversation.updated": ChatwootConversationEvent;
  "conversation.status_changed": ChatwootConversationEvent;
  "conversation.typing_on": ChatwootTyping;
  "conversation.typing_off": ChatwootTyping;
  "presence.update": ChatwootPresence;
};
