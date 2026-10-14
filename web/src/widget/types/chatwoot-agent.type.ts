/** A member of staff or the agent bot, as a conversation's assignee or a typing event names them. */
export type ChatwootAgent = {
  readonly id: number;
  readonly name: string;
  readonly available_name?: string;
  readonly type: "user" | "agent_bot";
  readonly availability_status?: "online" | "busy" | "offline";
};
