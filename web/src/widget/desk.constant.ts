import type { Desk } from "./types/desk.type";

/** A visitor with no conversation yet. */
export const NoChat: Desk = {
  status: "bot",
  assigneeName: null,
  staffOnline: false,
  chatwoot: null,
};
