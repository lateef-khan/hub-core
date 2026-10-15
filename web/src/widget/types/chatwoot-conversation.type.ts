import type { ChatwootStatus } from "./chatwoot-status.type";

/** A conversation, as the Client API answers it. The socket's copy has no `uuid`. */
export type ChatwootConversation = {
  /** The display id, which every Client API path names. */
  readonly id: number;
  /** What the Hub's conversation id is made from: `cw_{uuid}`. */
  readonly uuid: string;
  readonly status: ChatwootStatus;
};
