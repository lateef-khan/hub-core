import type { ChatwootStatus } from "@/widget/types/chatwoot-status.type";

import type { HandoffState } from "./handoff-state.type";

/** The desk as the widget holds it: what the visitor is told, and Chatwoot's own status. */
export type Desk = HandoffState & {
  /** `null` until the visitor has a conversation. */
  readonly chatwoot: ChatwootStatus | null;
};
