/** One tool call, with what it answered once it has. */
export type BotTool = {
  readonly callId: string;
  readonly name: string;
  readonly argsText: string;
  readonly result?: unknown;
  readonly failed?: boolean;
};
