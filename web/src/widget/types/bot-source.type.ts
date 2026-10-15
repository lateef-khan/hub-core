/** One source the answer cited, as AgentCore spells it. */
export type BotSource = {
  readonly id: string;
  readonly call_id?: string;
  readonly source_type?: string;
  readonly title?: string;
  readonly locator?: string;
  readonly url?: string | null;
  readonly media_type?: string;
  readonly origin?: string;
};
