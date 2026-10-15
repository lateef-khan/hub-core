import type { AssistantRuntime } from "@assistant-ui/react";

import type { ChatwootMessage } from "@/widget/types/chatwoot-message.type";
import type { ChatwootConversationEvent } from "@/widget/types/chatwoot-conversation-event.type";
import type { ChatwootPresence } from "@/widget/types/chatwoot-presence.type";
import type { OlderMessagesSource } from "@/shared/types/older-messages-source.type";

import type { HandoffState } from "./handoff-state.type";
import type { WidgetChat } from "./widget-chat.type";

/** What the widget hands `AssistantRuntimeProvider`, and the ways the socket reaches in. */
export type WidgetRuntime = {
  readonly runtime: AssistantRuntime;
  /** Where the chat stands. */
  readonly desk: HandoffState;
  /** The visitor's Chatwoot side, once started. The socket opens on it. */
  readonly chat: WidgetChat | null;
  /** Takes one pushed message. Answers whether it is a staff reply the visitor has not seen. */
  receive(message: ChatwootMessage): boolean;
  /** Takes one pushed change of the conversation's status or assignee. */
  move(event: ChatwootConversationEvent): void;
  /** Takes one pushed presence. */
  presence(push: ChatwootPresence): void;
  /** Reads the newest conversation and its newest page again. */
  sync(): Promise<void>;
  /** Tells a person on the chat whether the visitor is typing. */
  sayTyping(on: boolean): void;
  /** Where the pages before what is held come from, or `undefined` until there is a conversation. */
  readonly older: OlderMessagesSource | undefined;
};
