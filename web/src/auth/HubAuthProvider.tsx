import { createContext, useContext, useMemo, type ReactNode } from "react";

/** Who is signed in, as far as the Hub parts need to show it. */
export type HubCaller = {
  readonly id: string;
  readonly name: string | null;
  readonly email: string | null;
};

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

/** Thrown when a request cannot be signed because the Implementation holds no access token. */
export class NotSignedInError extends Error {
  constructor(message = "You are signed out.") {
    super(message);
    this.name = "NotSignedInError";
  }
}

/** The Implementation's token source. */
export type HubTokenSource = (options: { readonly refresh: boolean }) => Promise<string | null>;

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

const HubAuthContext = createContext<HubAuth | null>(null);

/**
 * Hands the Implementation's sign-in to every Hub part under it.
 *
 * Hub Core never knows how a Caller signs in (ADR 0002); this provider is the only place sign-in
 * reaches the web package. A 401 on a cached token is retried once with a fresh one, because the
 * host's clock and the cache's clock never agree exactly on when a token died.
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

export type HubVisitorProviderProps = {
  /** The Visitor's `fetch`: it names the Visitor on each request and carries no token. */
  fetch: HubAuth["fetch"];
  children: ReactNode;
};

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

function signedFetch(getToken: HubTokenSource): HubAuth["fetch"] {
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
