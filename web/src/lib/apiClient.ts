import { createClient, createConfig, type Client } from "../api/client";

/**
 * The generated client, and the one thing that is not generated about it.
 *
 * Everything under `src/api/` is written by `openapi-ts` from `openapi/hub.json` and is not edited.
 * This module is the seam beside it: it owns how a refusal is reported, and it is where a test
 * gets a client that reaches no network.
 */

/**
 * A request the host refused, with the status it refused it with.
 *
 * The status is on the object as well as in the message. A caller telling 404 from 500 is telling
 * "no unit carries that number" from "the database is down", and those are different things to put
 * on a screen; reading it back out of the sentence would be the kind of parsing that breaks the
 * first time the sentence is reworded. `title` and `detail` carry the same distinction for a
 * problem-detail body: a 409 the inbox raises names who beat the caller to a claim in `title`, and
 * a 409 Settings raises names which app already has the email in `detail`. Both belong on the
 * object rather than buried in a message string a caller would have to parse back out.
 */
export class HostRefusedError extends Error {
  /**
   * Builds the refusal.
   *
   * @param status The status the host answered with.
   * @param path What was asked for.
   * @param title The problem-detail body's `title`, or `null` when the host sent none.
   * @param detail The problem-detail body's `detail`, or `null` when the host sent none.
   */
  constructor(
    readonly status: number,
    path: string,
    readonly title: string | null = null,
    readonly detail: string | null = null,
  ) {
    super(`the host answered ${status} for ${path}.`);
    this.name = "HostRefusedError";
  }
}

/** The part of `fetch` this package injects. The signed-in `fetch` is one, and so is a test's stand-in. */
export type FetchLike = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

/**
 * Reads a refused response's `title` and `detail`, when it sent them.
 *
 * A problem-detail body is the only shape this looks for; a plain 401 or 404 with an empty body,
 * or a body of some other content type, answers both `null` rather than throwing a second time on
 * top of the refusal it is already reporting.
 *
 * @param response The refused response, not yet read.
 * @returns The body's `title` and `detail`, each `null` when absent.
 */
async function problemFieldsOf(
  response: Response,
): Promise<{ title: string | null; detail: string | null }> {
  if (!(response.headers.get("content-type") ?? "").startsWith("application/problem+json")) {
    return { title: null, detail: null };
  }

  try {
    const body: unknown = await response.clone().json();

    const field = (name: string): string | null => {
      if (typeof body !== "object" || body === null) return null;
      const value = (body as Record<string, unknown>)[name];
      return typeof value === "string" ? value : null;
    };

    return { title: field("title"), detail: field("detail") };
  } catch {
    return { title: null, detail: null };
  }
}

/**
 * Makes a refused request throw, with the status in the message.
 *
 * The status is there on purpose. A thread list that silently empties is the failure this seam
 * exists to make visible, and 404 versus 500 is the difference between "somebody else's thread"
 * and "the host is broken". `throwOnError` alone would throw the response body, which for a 401 or
 * a 404 here is empty.
 *
 * @param target The client to install the check on.
 * @returns The same client.
 */
function refusalsThrow(target: Client): Client {
  target.interceptors.response.use(async (response, request) => {
    if (!response.ok) {
      const { pathname, search } = new URL(request.url);
      const { title, detail } = await problemFieldsOf(response);

      throw new HostRefusedError(response.status, `${pathname}${search}`, title, detail);
    }

    return response;
  });

  return target;
}

/**
 * Builds a client that sends its requests somewhere else.
 *
 * @param send What the client calls: the signed-in `fetch`, the Visitor's, or a test's stand-in.
 * @returns A client of its own.
 */
export function createApiClient(send: FetchLike): Client {
  return refusalsThrow(
    createClient(createConfig({ baseUrl: "", fetch: send, throwOnError: true })),
  );
}
