import { createContext, useContext, useMemo } from "react";

import type { HubAuth } from "./types/hub-auth.type";
import type { HubTokenSource } from "./types/hub-token-source.type";
import type { HubAuthProviderProps } from "./types/hub-auth-provider-props.type";
import type { HubVisitorProviderProps } from "./types/hub-visitor-provider-props.type";

/** Thrown when a request cannot be signed because the Implementation holds no access token. */
export class NotSignedInError extends Error {
  constructor(message = "You are signed out.") {
    super(message);
    this.name = "NotSignedInError";
  }
}

const HubAuthContext = createContext<HubAuth | null>(null);

/**
 * Hands the Implementation's sign-in to every Hub part under it.
 *
 * Hub Core never knows how a Caller signs in (ADR 0002), except in `AuthGate`, which wraps this
 * provider; this provider is the only place sign-in reaches the other parts. A 401 on a cached
 * token is retried once with a fresh one, because the host's clock and the cache's clock never
 * agree exactly on when a token died.
 */
export function HubAuthProvider({
  getToken,
  caller,
  signOut,
  loginUrl,
  children,
}: HubAuthProviderProps) {
  const value = useMemo<HubAuth>(
    () => ({ fetch: signedFetch(getToken), caller, signOut, loginUrl }),
    [getToken, caller, signOut, loginUrl],
  );

  return <HubAuthContext value={value}>{children}</HubAuthContext>;
}

/**
 * Stands in for a {@link HubAuthProvider} where nobody signs in: the embeddable widget. Hub parts
 * under it send with the given `fetch` as it is.
 */
export function HubVisitorProvider({ fetch, children }: HubVisitorProviderProps) {
  const value = useMemo<HubAuth>(
    () => ({
      fetch,
      caller: null,
      signOut: () => Promise.resolve(),
      loginUrl: (returnTo) => returnTo,
    }),
    [fetch],
  );

  return <HubAuthContext value={value}>{children}</HubAuthContext>;
}

/** The Implementation's sign-in, for a Hub part. Throws outside a {@link HubAuthProvider}. */
export function useHubAuth(): HubAuth {
  const value = useContext(HubAuthContext);

  if (!value) throw new Error("useHubAuth needs a HubAuthProvider above it.");

  return value;
}

function signedFetch(getToken: HubTokenSource | undefined): HubAuth["fetch"] {
  // A cookie session: the browser signs every same-origin request itself.
  if (!getToken) return (input, init) => fetch(input, init);

  return async (input, init) => {
    const token = await getToken({ refresh: false });

    if (!token) throw new NotSignedInError();

    const response = await send(input, init, token);

    if (response.status !== 401) return response;

    const fresh = await getToken({ refresh: true });

    return fresh && fresh !== token ? send(input, init, fresh) : response;
  };
}

function send(
  input: RequestInfo | URL,
  init: RequestInit | undefined,
  token: string,
): Promise<Response> {
  const headers = new Headers(
    init?.headers ?? (input instanceof Request ? input.headers : undefined),
  );

  headers.set("Authorization", `Bearer ${token}`);

  // A Request's body can be read once, and a retry needs it again.
  const target = input instanceof Request ? input.clone() : input;

  return fetch(target, { ...init, headers });
}
