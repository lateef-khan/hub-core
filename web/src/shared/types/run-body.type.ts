import type { WireMessage } from "./wire-message.type";

/** The parts of a `RunAgentInput` this module reads or writes. */
export type RunBody = {
  threadId?: unknown;
  messages?: WireMessage[];
  resume?: unknown;
  forwardedProps?: Record<string, unknown> | null;
  [key: string]: unknown;
};
