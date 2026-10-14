import type { ReactNode } from "react";

import type { HubAuth } from "./hub-auth.type";

export type HubVisitorProviderProps = {
  /** The Visitor's `fetch`: it names the Visitor on each request and carries no token. */
  fetch: HubAuth["fetch"];
  children: ReactNode;
};
