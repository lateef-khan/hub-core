import type { ReactNode } from "react";

export type AuthGateProps = {
  /** The Implementation's name for the Hub, as the notices say it: "<title> is closed to you." */
  title: string;
  /** The host's sign-in route, which takes `?returnUrl=`. Defaults to Hub Core's `/signin`. */
  loginUrl?: string | undefined;
  children: ReactNode;
};
