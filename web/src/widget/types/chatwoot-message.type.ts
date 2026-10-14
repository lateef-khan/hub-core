import type { ChatwootSenderType } from "./chatwoot-sender-type.type";

/** One message, from the Client API or from the socket. */
export type ChatwootMessage = {
  readonly id: number;
  readonly content: string | null;
  /** One of {@link ChatwootMessageType}. */
  readonly message_type: number;
  /** Hub Core stamps `channel` on every line it posts (`DeskChannelStamp`); a message with none is the web chat's. */
  readonly content_attributes?: { readonly channel?: string };
  readonly content_type: string;
  /** Seconds since the epoch. */
  readonly created_at: number;
  readonly conversation_id: number;
  readonly sender?: {
    readonly id: number;
    readonly name: string;
    readonly available_name?: string;
    readonly type: ChatwootSenderType;
  };
};
