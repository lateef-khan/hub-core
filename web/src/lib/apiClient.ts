/**
 * How the browser reads the host's JSON, and how it reports a refusal.
 *
 * Stands in for the generated client until it lands; `src/api/hubApi.ts` is its only caller.
 */

/**
 * A request the host refused, with the status it refused it with.
 *
 * The status is on the object as well as in the message. A caller telling 404 from 500 is telling
 * "no thread carries that id" from "the database is down", and those are different things to put
 * on a screen; reading it back out of the sentence would break the first time the sentence is
 * reworded. `title` and `detail` carry the same distinction for a problem-detail body.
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

/** The part of `fetch` the Hub parts inject: the signed one, the Visitor's, or a test's stand-in. */
export type FetchLike = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

/**
 * Reads a refused response's `title` and `detail`, when it sent them.
 *
 * A problem-detail body is the only shape this looks for; an empty body, or one of another content
 * type, answers both `null` rather than throwing a second time on top of the refusal.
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
 * Sends a request and throws {@link HostRefusedError} unless the host answered 2xx.
 *
 * @param send How the request reaches the host.
 * @param path The path and query to ask for.
 * @param init The request.
 * @returns The response, known to be ok.
 */
export async function requestOk(
    send: FetchLike,
    path: string,
    init?: RequestInit,
): Promise<Response> {
    const response = await send(path, init);

    if (!response.ok) {
        const { title, detail } = await problemFieldsOf(response);

        throw new HostRefusedError(response.status, path, title, detail);
    }

    return response;
}

/** {@link requestOk}, with the body read as JSON. */
export async function requestJson<T>(
    send: FetchLike,
    path: string,
    init?: RequestInit,
): Promise<T> {
    return (await requestOk(send, path, init)).json() as Promise<T>;
}
