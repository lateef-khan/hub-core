import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { HubAuthProvider, NotSignedInError, useHubAuth } from "../hub-auth-provider";
import type { HubTokenSource } from "../types/hub-token-source.type";

let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
  fetchMock = vi.fn().mockResolvedValue(new Response("ok", { status: 200 }));
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

/** The Authorization header on the nth request sent. */
function sentAuthorization(call = 0): string | null {
  const init = fetchMock.mock.calls[call]?.[1] as RequestInit | undefined;
  return new Headers(init?.headers).get("Authorization");
}

function signedFetch(getToken?: HubTokenSource) {
  const wrapper = ({ children }: { children: ReactNode }) => (
    <HubAuthProvider
      getToken={getToken}
      caller={null}
      signOut={async () => {}}
      loginUrl={(returnTo) => `/login?returnTo=${returnTo}`}
    >
      {children}
    </HubAuthProvider>
  );

  return renderHook(() => useHubAuth(), { wrapper }).result.current;
}

describe("HubAuthProvider fetch", () => {
  test("signs the request with the Implementation's token", async () => {
    const auth = signedFetch(async () => "jwt-abc");

    await auth.fetch("/v1/threads", { method: "POST" });

    expect(sentAuthorization()).toBe("Bearer jwt-abc");
  });

  test("a 401 is retried once with a refreshed token", async () => {
    const getToken = vi.fn<HubTokenSource>(async ({ refresh }) =>
      refresh ? "jwt-new" : "jwt-abc",
    );
    fetchMock
      .mockResolvedValueOnce(new Response("", { status: 401 }))
      .mockResolvedValue(new Response("ok", { status: 200 }));

    const response = await signedFetch(getToken).fetch("/v1/threads", {
      method: "POST",
      body: "{}",
    });

    expect(response.status).toBe(200);
    expect(sentAuthorization(0)).toBe("Bearer jwt-abc");
    expect(sentAuthorization(1)).toBe("Bearer jwt-new");
  });

  test("a 401 that a refresh cannot change is handed back, not retried", async () => {
    fetchMock.mockResolvedValue(new Response("", { status: 401 }));

    const response = await signedFetch(async () => "jwt-abc").fetch("/v1/threads");

    expect(response.status).toBe(401);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  test("never sends an unsigned request", async () => {
    // A turn that goes out with no header is refused, and reads as the page failing for no reason.
    await expect(signedFetch(async () => null).fetch("/v1/threads")).rejects.toBeInstanceOf(
      NotSignedInError,
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });

  test("passes the caller's own headers and body through", async () => {
    await signedFetch(async () => "jwt-abc").fetch("/v1/threads", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Test-Header": "s1" },
      body: "{}",
    });

    const init = fetchMock.mock.calls[0][1] as RequestInit;
    const headers = new Headers(init.headers);

    expect(headers.get("Content-Type")).toBe("application/json");
    expect(headers.get("X-Test-Header")).toBe("s1");
    expect(init.body).toBe("{}");
  });

  test("keeps the headers a Request already carries", async () => {
    // Headers passed as init replace the Request's own, so the token has to join them.
    const request = new Request("http://localhost/v1/threads/t1", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    });

    await signedFetch(async () => "jwt-abc").fetch(request);

    const headers = new Headers((fetchMock.mock.calls[0][1] as RequestInit).headers);

    expect(headers.get("Content-Type")).toBe("application/json");
    expect(headers.get("Authorization")).toBe("Bearer jwt-abc");
  });

  test("with no token source the request goes out as it is, and a 401 is not retried", async () => {
    // A cookie session: the browser attaches the cookie, so there is no token to add or to refresh.
    fetchMock.mockResolvedValue(new Response("", { status: 401 }));

    const response = await signedFetch().fetch("/v1/threads", { method: "POST", body: "{}" });

    expect(response.status).toBe(401);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(sentAuthorization()).toBeNull();
  });
});
