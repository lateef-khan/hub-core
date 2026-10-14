import type { WireTurnMessage } from "./wire-turn-message.type";

/** One page as the route spells it. */
export type WireTurnsPage = {
  readonly messages: readonly WireTurnMessage[];
  readonly nextCursor: string | null;
};
