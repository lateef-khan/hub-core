/** The part of `fetch` this package injects. The signed-in `fetch` is one, and so is a test's stand-in. */
export type FetchLike = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
