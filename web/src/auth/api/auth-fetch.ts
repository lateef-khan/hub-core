import { NotSignedInError } from "../hub-auth-provider";
import { SIGN_IN_PATH } from "../auth.constant";

/**
 * `fetch` for the host's API. The ERP signs a Person in to the host, and the host keeps them in
 * its own session cookie, which the browser sends with every same-origin request. So nothing is
 * attached here: a 401 only means the session ended, and the way back is a trip through the ERP.
 */

let loginUrlInUse = SIGN_IN_PATH;

/**
 * Points {@link authFetch} at the sign-in route the mounted `AuthGate` names. The returned function
 * puts the default back, for when the gate leaves.
 */
export function setAuthFetchLoginUrl(loginUrl: string): () => void {
  loginUrlInUse = loginUrl;
  return () => {
    loginUrlInUse = SIGN_IN_PATH;
  };
}

/** The host's sign-in, told where to send the Person back to. It goes through the ERP. */
export function signInUrl(returnTo: string, loginUrl: string = SIGN_IN_PATH): string {
  return `${loginUrl}?returnUrl=${encodeURIComponent(returnTo)}`;
}

/** Sends this page (the tab, or the frame it lives in) through the ERP's sign-in and back here. */
export function goSignIn(loginUrl: string = SIGN_IN_PATH): void {
  const { pathname, search, hash } = window.location;
  window.location.replace(signInUrl(pathname + search + hash, loginUrl));
}

/**
 * `fetch` that sends a refused session through the ERP's sign-in. Throws {@link NotSignedInError}
 * after, so the caller stops: the page is already on its way.
 */
export async function authFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  const response = await fetch(input, init);

  if (response.status === 401) {
    goSignIn(loginUrlInUse);
    throw new NotSignedInError("Your session ended.");
  }

  return response;
}
