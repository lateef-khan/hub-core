/** Who among staff is reachable, by user id. A user who is not listed is offline. */
export type ChatwootPresence = {
  readonly account_id: number;
  readonly users: Readonly<Record<string, "online" | "busy" | "offline">>;
};
