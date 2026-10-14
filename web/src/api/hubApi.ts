import { requestJson, requestOk, type FetchLike } from "@/lib/apiClient";

/**
 * The Hub routes the chat parts call, written by hand over {@link requestJson}.
 *
 * Task 18 replaces this file with a client generated from the host's OpenAPI document. Each
 * function is one endpoint, so the replacement is a rename of the imports and nothing else.
 */

/** Where the host maps the thread list. */
export const ThreadsPath = "/v1/threads";

/** Where the host answers the widget's Chatwoot settings, without a sign-in. */
export const WidgetSettingsPath = "/v1/public/widget/settings";

export type ThreadStatus = "regular" | "archived";

/** One thread, exactly as the host writes it. */
export type ThreadSummary = {
  remoteId: string;
  status: ThreadStatus;
  externalId: null | string;
  title: null | string;
  lastMessageAt: null | string;
  custom: null | { [key: string]: unknown };
};

/** One page of the caller's threads. */
export type ThreadPage = {
  threads: ThreadSummary[];
  nextCursor: null | string;
};

/** What a thread's creation answers with. */
export type ThreadCreated = {
  remoteId: string;
  externalId: null | string;
};

/** Where Chatwoot is and which inbox the widget speaks to. */
export type WidgetSettings = {
  chatwootBaseUrl: string;
  chatwootInboxIdentifier: string;
};

const threadPath = (remoteId: string) => `${ThreadsPath}/${encodeURIComponent(remoteId)}`;

/** `GET /v1/threads`: one page of the caller's threads, after `after` when given. */
export function listThreads(send: FetchLike, after?: string): Promise<ThreadPage> {
  const query = after ? `?${new URLSearchParams({ after })}` : "";

  return requestJson<ThreadPage>(send, `${ThreadsPath}${query}`);
}

/** `POST /v1/threads`: makes a thread on the host, which mints its id. */
export function createThread(send: FetchLike): Promise<ThreadCreated> {
  return requestJson<ThreadCreated>(send, ThreadsPath, { method: "POST" });
}

/** `GET /v1/threads/{remoteId}`. */
export function getThread(send: FetchLike, remoteId: string): Promise<ThreadSummary> {
  return requestJson<ThreadSummary>(send, threadPath(remoteId));
}

/** `PATCH /v1/threads/{remoteId}`: changes only the fields the body names. */
export async function updateThread(
  send: FetchLike,
  remoteId: string,
  body: Record<string, unknown>,
): Promise<void> {
  await requestOk(send, threadPath(remoteId), {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

/** `DELETE /v1/threads/{remoteId}`. */
export async function deleteThread(send: FetchLike, remoteId: string): Promise<void> {
  await requestOk(send, threadPath(remoteId), { method: "DELETE" });
}

/** `GET /v1/public/widget/settings`: answers 503 when the host has no Chatwoot set up. */
export function getWidgetSettings(send: FetchLike): Promise<WidgetSettings> {
  return requestJson<WidgetSettings>(send, WidgetSettingsPath);
}

/** One app on the Launcher, exactly as the host writes it. */
export type HubTile = {
  id: string;
  name: string;
  url: string;
  opensInNewTab: boolean;
};

/** `GET /v1/hub/apps`: the tiles the caller's Launcher shows, in drawing order. */
export function listHubApps(send: FetchLike): Promise<{ tiles: HubTile[] }> {
  return requestJson<{ tiles: HubTile[] }>(send, "/v1/hub/apps");
}

/** `POST /v1/hub/{app}/sign-in`: a one-time link into the app for the caller alone. */
export function openHubApp(send: FetchLike, app: string): Promise<{ url: string }> {
  return requestJson<{ url: string }>(send, `/v1/hub/${encodeURIComponent(app)}/sign-in`, {
    method: "POST",
  });
}
