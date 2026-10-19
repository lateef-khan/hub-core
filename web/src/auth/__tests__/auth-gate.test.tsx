import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { authFetch } from "../api/auth-fetch";
import { AuthGate, useSignedIn } from "../auth-gate";
import { NotSignedInError, useHubAuth } from "../hub-auth-provider";

const me = {
  id: "p-1",
  name: "Dana",
  email: "dana@x.test",
  banned: false,
  permissions: [],
  agent: null,
};

function answerMe(status: number, body: unknown = me) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status })));
}

/**
 * `window.location.replace` cannot be called for real in a test: it would tear down the document.
 * Only the fields the gate reads are given.
 */
function stubNavigation(pathname: string) {
  const replace = vi.fn();
  const assign = vi.fn();
  vi.spyOn(window, "location", "get").mockReturnValue({
    pathname,
    search: "?x=1",
    hash: "#top",
    replace,
    assign,
  } as unknown as Location);
  return { replace, assign };
}

function WhoAmI() {
  const hub = useHubAuth();
  return (
    <>
      <p>{useSignedIn().name}</p>
      <p>{hub.caller?.email}</p>
      <button onClick={() => void hub.signOut()}>sign out</button>
      <p>{hub.loginUrl("/back")}</p>
    </>
  );
}

let navigation: ReturnType<typeof stubNavigation>;

beforeEach(() => {
  navigation = stubNavigation("/chat/t-1");
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("AuthGate", () => {
  test("sends a signed-out visitor through the ERP and back to the page they were on", async () => {
    answerMe(401, {});

    render(
      <AuthGate title="Acme">
        <p>the app</p>
      </AuthGate>,
    );

    await waitFor(() =>
      expect(navigation.replace).toHaveBeenCalledWith(
        "/signin?returnUrl=%2Fchat%2Ft-1%3Fx%3D1%23top",
      ),
    );
    expect(screen.queryByText("the app")).toBeNull();
  });

  test("sends a signed-out visitor to the sign-in route the host names", async () => {
    answerMe(401, {});

    render(
      <AuthGate title="Acme" loginUrl="/erp/signin">
        <p>the app</p>
      </AuthGate>,
    );

    await waitFor(() =>
      expect(navigation.replace).toHaveBeenCalledWith(
        "/erp/signin?returnUrl=%2Fchat%2Ft-1%3Fx%3D1%23top",
      ),
    );
  });

  test("says why a person the ERP turned off gets nothing, by the host's title, and does not send them to sign in", async () => {
    answerMe(200, { ...me, banned: true });

    render(
      <AuthGate title="Acme">
        <p>the app</p>
      </AuthGate>,
    );

    await screen.findByText(
      "Your ERP user is turned off, so Acme is closed to you. Ask an ERP admin.",
    );
    expect(screen.queryByText("the app")).toBeNull();
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  test("draws the app for a signed-in person, and tells it who they are", async () => {
    answerMe(200);

    render(
      <AuthGate title="Acme">
        <WhoAmI />
      </AuthGate>,
    );

    await screen.findByText("Dana");
    screen.getByText("dana@x.test");
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  test("hands the Hub parts a sign-out through the host and a sign-in that returns to where they were", async () => {
    answerMe(200);

    render(
      <AuthGate title="Acme" loginUrl="/erp/signin">
        <WhoAmI />
      </AuthGate>,
    );

    await screen.findByText("Dana");
    screen.getByText("/erp/signin?returnUrl=%2Fback");
    screen.getByText("sign out").click();
    expect(navigation.assign).toHaveBeenCalledWith("/signout");
  });

  test("draws nothing but a notice when the host cannot say who is signed in", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    answerMe(500, {});

    render(
      <AuthGate title="Acme">
        <p>the app</p>
      </AuthGate>,
    );

    await screen.findByText("Acme could not check your sign-in. Reload the page to try again.");
    expect(screen.queryByText("the app")).toBeNull();
    expect(navigation.replace).not.toHaveBeenCalled();
  });
});

describe("authFetch", () => {
  test("returns what the host answered", async () => {
    answerMe(200, { ok: true });

    const response = await authFetch("/v1/x");

    expect(response.status).toBe(200);
    expect(navigation.replace).not.toHaveBeenCalled();
  });

  test("sends a refused session through the ERP and stops the caller", async () => {
    answerMe(401, {});

    await expect(authFetch("/v1/x")).rejects.toBeInstanceOf(NotSignedInError);
    expect(navigation.replace).toHaveBeenCalledWith(
      "/signin?returnUrl=%2Fchat%2Ft-1%3Fx%3D1%23top",
    );
  });

  test("sends a refused session to the sign-in route the mounted AuthGate names", async () => {
    answerMe(200);
    render(
      <AuthGate title="Acme" loginUrl="/erp/signin">
        <WhoAmI />
      </AuthGate>,
    );
    await screen.findByText("Dana");
    answerMe(401, {});

    await expect(authFetch("/v1/x")).rejects.toBeInstanceOf(NotSignedInError);
    expect(navigation.replace).toHaveBeenCalledWith(
      "/erp/signin?returnUrl=%2Fchat%2Ft-1%3Fx%3D1%23top",
    );
  });
});
