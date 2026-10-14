import type { HandoffStatus } from "./handoff-status.type";

/** Where the chat stands, and who from staff is on it. */
export type HandoffState = {
  readonly status: HandoffStatus;
  /** The member of staff on the chat. Never the agent bot. */
  readonly assigneeName: string | null;
  readonly staffOnline: boolean;
};
