import type { CreateClientConfig } from "./api/client.gen";

/**
 * How every generated call reaches the host.
 *
 * The base URL is emptied. The document names `http://localhost/` because that is where the test
 * server that wrote it was listening; the parts are served by the host they talk to, so every path
 * is its own origin's.
 *
 * `throwOnError` is not a preference. The client's default is to answer `{ data, error }` and never
 * throw, and the thread list adapter is built on a refusal being thrown. See `shared/api-client.ts` for
 * what is actually thrown.
 *
 * No `fetch` is set here, and that is deliberate. Who is signed in is a React context
 * (`useHubAuth`), not a module, so a client takes its `fetch` from `createApiClient(send)` and each
 * call passes that client. A call that forgets to is refused rather than sent unsigned.
 */
export const createClientConfig: CreateClientConfig = (config) => ({
  ...config,
  baseUrl: "",
  fetch: () =>
    Promise.reject(new Error("Pass a client made by createApiClient(useHubAuth().fetch).")),
  throwOnError: true,
});
