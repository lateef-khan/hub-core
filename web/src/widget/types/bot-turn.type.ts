import type { BotTool } from "./bot-tool.type";
import type { BotSource } from "./bot-source.type";

/** One run of words, or one tool call by its id, in the order the answer arrived. */
type BotItem =
  | { readonly type: "text"; readonly messageId: string; readonly text: string }
  | { readonly type: "tool"; readonly callId: string };

/** The answer so far. */
export type BotTurn = {
  readonly items: readonly BotItem[];
  readonly tools: readonly BotTool[];
  readonly sources: readonly BotSource[];
  /** The stage the conversation is in, from the run's state snapshots. */
  readonly stage: string | null;
  /** Whether the stage the turn moved to ends the conversation. */
  readonly isTerminal: boolean;
  /** Why AgentCore refused or ended the run, when it did. */
  readonly error: { readonly code: string | null; readonly message: string } | null;
};
