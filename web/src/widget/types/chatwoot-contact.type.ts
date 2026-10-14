/** The visitor's contact, as `POST …/contacts` answers it. */
export type ChatwootContact = {
  readonly id: number;
  readonly source_id: string;
  /** What the socket subscribes with. */
  readonly pubsub_token: string;
  readonly name: string;
};
