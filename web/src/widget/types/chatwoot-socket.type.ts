import type { ChatwootEvents } from "./chatwoot-events.type.ts";

/** An open socket, as a feature holds it. */
export type ChatwootSocket = {
  /** Hears one event. Answers how to stop hearing it. */
  on<E extends keyof ChatwootEvents>(
    event: E,
    handler: (data: ChatwootEvents[E]) => void,
  ): () => void;
  /** Fires on every open, the first and each reconnect. Answers how to stop. */
  onOpen(handler: () => void): () => void;
  /** Ends the socket. Safe to call more than once. */
  close(): void;
};
