import type { ReactNode } from "react";

import type { HubTokenSource } from "./hub-token-source.type";
import type { HubCaller } from "./hub-caller.type";

export type HubAuthProviderProps = {
  /**
   * Reads the Caller's access token. With `refresh`, it must not answer from a cache: the provider
   * asks that way once, after the host refused the cached token with a 401. Leave it out when the
   * host signs its Callers in with its own session cookie: requests then go out as they are, and
   * the browser attaches the cookie.
   */
  getToken?: HubTokenSource;
  caller: HubCaller | null;
  signOut: () => Promise<void>;
  loginUrl: (returnTo: string) => string;
  children: ReactNode;
};
