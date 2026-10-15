/** Who is signed in, as far as the Hub parts need to show it. */
export type HubCaller = {
  readonly id: string;
  readonly name: string | null;
  readonly email: string | null;
};
