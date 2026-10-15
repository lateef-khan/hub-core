import type { ReactNode } from "react";

import type { HubTokenSource } from "./hub-token-source.type";
import type { HubCaller } from "./hub-caller.type";

export type HubAuthProviderProps = {
  /**
   * Reads the Caller's access token. With `refresh`, it must not answer from a cache: the provider
   * asks that way once, after the host refused the cached token with a 401.
   */
  getToken: HubTokenSource;
  caller: HubCaller | null;
  signOut: () => Promise<void>;
  loginUrl: (returnTo: string) => string;
  children: ReactNode;
};
