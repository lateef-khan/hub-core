import type { HubCaller } from "./hub-caller.type";

/** What every Hub part gets from the Implementation: a signed `fetch`, who is asking, and the way out. */
export type HubAuth = {
  /** `fetch` with the Caller's access token attached. Throws {@link NotSignedInError} when there is none. */
  readonly fetch: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
  /** The signed-in Person, or `null` before sign-in resolves. */
  readonly caller: HubCaller | null;
  /** Ends the session. */
  readonly signOut: () => Promise<void>;
  /** The Implementation's sign-in page, told where to send the Person back to afterwards. */
  readonly loginUrl: (returnTo: string) => string;
};
