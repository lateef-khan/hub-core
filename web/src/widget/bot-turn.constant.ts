import type { BotTurn } from "./types/bot-turn.type";

export const NoTurn: BotTurn = {
  items: [],
  tools: [],
  sources: [],
  stage: null,
  isTerminal: false,
  error: null,
};
