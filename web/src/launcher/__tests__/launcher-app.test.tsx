import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { HubAuthProvider } from "@/auth/hub-auth-provider";

/**
 * The Launcher's two routes are mocked rather than the network under them. The Implementation's
 * sign-in is a provider with a fixed signed-in Person for the banner's account menu and a
 * `signOut` that can be watched.
 */
vi.mock("@/api/sdk.gen", () => ({ listHubApps: vi.fn(), openHubApp: vi.fn() }));

const { listHubApps, openHubApp } = await import("@/api/sdk.gen");

const { LauncherApp } = await import("../launcher-app");

const signOut = vi.fn<() => Promise<void>>();

function Signed({ children }: { children: ReactNode }) {
  return (
    <HubAuthProvider
      getToken={() => Promise.resolve("test-token")}
      caller={{ id: "u-1", name: "Ada Lovelace", email: "ada@example.test" }}
      signOut={signOut}
      loginUrl={(returnTo) => `/login?returnTo=${encodeURIComponent(returnTo)}`}
    >
      {children}
    </HubAuthProvider>
  );
}

function renderHub(props: { accessRemoved?: boolean; deskHintKey?: string } = {}) {
  return render(
    <LauncherApp title="Test Hub" adminHint="Ask an admin if this is a mistake." {...props} />,
    {
      wrapper: Signed,
    },
  );
}

type Tile = { id: string; name: string; url: string; opensInNewTab?: boolean };

const ALL_TILES: Record<string, Tile> = {
  chat: { id: "chat", name: "Chat", url: "/chat/", opensInNewTab: false },
  desk: { id: "desk", name: "Desk", url: "https://desk.example.test/app", opensInNewTab: false },
  crm: { id: "crm", name: "CRM", url: "https://crm.example.test/", opensInNewTab: false },
  erp: { id: "erp", name: "ERP", url: "https://erp.example.test/desk", opensInNewTab: false },
};

function tiles(...ids: Array<keyof typeof ALL_TILES>): Tile[] {
  return ids.map((id) => ALL_TILES[id]);
}

function serveTiles(list: Tile[]) {
  vi.mocked(listHubApps).mockResolvedValue({ data: { tiles: list } } as never);
}

function postToHub(data: unknown, origin = window.location.origin) {
  act(() => {
    window.dispatchEvent(new MessageEvent("message", { data, origin }));
  });
}

async function openTile(name: string) {
  fireEvent.click(await screen.findByText(name));
}

/** `window.location.replace` cannot be called for real in a test: it would tear down the document. */
function stubNavigation() {
  const replace = vi.fn();
  vi.spyOn(window, "location", "get").mockReturnValue({
    origin: window.location.origin,
    pathname: "/",
    search: "",
    hash: "",
    replace,
  } as unknown as Location);
  return replace;
}

async function openAccountMenuAndSignOut() {
  fireEvent.keyDown(screen.getByRole("button", { name: "Account" }), { key: "Enter" });
  fireEvent.click(await screen.findByText("Sign out"));
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(signOut).mockResolvedValue(undefined as never);
  window.history.replaceState(null, "", "/");
  window.localStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("LauncherApp", () => {
  test("tells a person whose access was removed whom to ask, and offers Sign out", async () => {
    serveTiles([]);
    renderHub({ accessRemoved: true });

    expect(await screen.findByText("Your access has been removed.")).toBeTruthy();
    expect(screen.getByText("Ask an admin if this is a mistake.")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Apps" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(signOut).toHaveBeenCalled());
  });

  test("names the signed-in person in the account menu", async () => {
    serveTiles(tiles("chat"));
    renderHub();

    fireEvent.keyDown(screen.getByRole("button", { name: "Account" }), { key: "Enter" });

    expect(await screen.findByText("Ada Lovelace")).toBeTruthy();
    expect(screen.getByText("ada@example.test")).toBeTruthy();
  });

  test("draws only the tiles the server returns", async () => {
    serveTiles(tiles("chat", "desk"));

    renderHub();

    expect(await screen.findByText("Desk")).toBeTruthy();
    expect(screen.getByText("Chat")).toBeTruthy();
    expect(screen.queryByText("CRM")).toBeNull();
    expect(screen.queryByText("Settings")).toBeNull();
  });

  test("preloads the Desk frame at start so its alerts work before it is opened", async () => {
    serveTiles(tiles("chat", "desk"));

    renderHub();

    const frame = (await screen.findByTitle("Desk")) as HTMLIFrameElement;
    expect(frame.src).toBe("https://desk.example.test/app");
    expect(openHubApp).not.toHaveBeenCalled();
    // The drawer is still what's on screen — preloading is not the same as opening.
    expect(screen.getByRole("heading", { name: "Test Hub" })).toBeTruthy();
  });

  test("lists an app that opens in a new tab as a link, and never frames it", async () => {
    window.history.replaceState(null, "", "/#crm");
    serveTiles([ALL_TILES.chat, { ...ALL_TILES.crm, opensInNewTab: true }]);

    renderHub();

    const link = await screen.findByRole("link", { name: /CRM/ });
    expect(link.getAttribute("href")).toBe("https://crm.example.test/");
    expect(link.getAttribute("target")).toBe("_blank");
    expect(screen.queryByTitle("CRM")).toBeNull();
  });

  test("remembers a dismissed Desk alert hint under the key it is given", async () => {
    serveTiles(tiles("chat", "desk"));
    renderHub({ deskHintKey: "my.hint" });

    fireEvent.click(await screen.findByRole("link", { name: /open desk/i }));

    expect(window.localStorage.getItem("my.hint")).toBe("1");
  });

  test("does not reload the tiles when the signed-in Caller is replaced by an equal one", async () => {
    serveTiles(tiles("chat", "desk"));
    const getToken = () => Promise.resolve("test-token");
    const loginUrl = (returnTo: string) => `/login?returnTo=${encodeURIComponent(returnTo)}`;

    function Harness({ name }: { name: string }) {
      return (
        <HubAuthProvider
          getToken={getToken}
          caller={{ id: "u-1", name, email: "ada@example.test" }}
          signOut={signOut}
          loginUrl={loginUrl}
        >
          <LauncherApp title="Test Hub" adminHint="Ask an admin if this is a mistake." />
        </HubAuthProvider>
      );
    }

    const { rerender } = render(<Harness name="Ada Lovelace" />);
    await screen.findByText("Desk");

    rerender(<Harness name="Ada Lovelace" />);
    vi.mocked(listHubApps).mockRejectedValue(new Error("network"));
    rerender(<Harness name="Ada L." />);
    await act(async () => {});

    expect(listHubApps).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Desk")).toBeTruthy();
    expect(screen.queryByText("Could not load your apps.")).toBeNull();
  });

  test("opens Desk at its home page, not a sign-in link", async () => {
    serveTiles(tiles("chat", "desk"));
    renderHub();

    await openTile("Desk");

    const frame = (await screen.findByTitle("Desk")) as HTMLIFrameElement;
    expect(frame.src).toBe("https://desk.example.test/app");
    expect(openHubApp).not.toHaveBeenCalled();
  });

  test("loads a one-time link when the Desk frame asks to sign in", async () => {
    serveTiles(tiles("chat", "desk"));
    vi.mocked(openHubApp).mockResolvedValue({
      data: { url: "https://desk.example.test/sign-in/tok-1" },
    } as never);
    renderHub();
    await openTile("Desk");
    await screen.findByTitle("Desk");

    postToHub({ type: "hub:needs-sign-in", app: "desk" });

    await waitFor(() =>
      expect(openHubApp).toHaveBeenCalledWith(
        expect.objectContaining({ throwOnError: true, path: { app: "desk" } }),
      ),
    );
    await waitFor(() => {
      const frame = screen.getByTitle("Desk") as HTMLIFrameElement;
      expect(frame.src).toBe("https://desk.example.test/sign-in/tok-1");
    });
  });

  test("loads a one-time link when a Linked app's frame asks to sign in", async () => {
    serveTiles(tiles("chat", "desk", "erp"));
    vi.mocked(openHubApp).mockResolvedValue({
      data: { url: "https://erp.example.test/sign-in/tok-1" },
    } as never);
    renderHub();
    await openTile("ERP");
    await screen.findByTitle("ERP");

    postToHub({ type: "hub:needs-sign-in", app: "erp" });

    await waitFor(() =>
      expect(openHubApp).toHaveBeenCalledWith(
        expect.objectContaining({ throwOnError: true, path: { app: "erp" } }),
      ),
    );
    await waitFor(() => {
      const frame = screen.getByTitle("ERP") as HTMLIFrameElement;
      expect(frame.src).toBe("https://erp.example.test/sign-in/tok-1");
    });
  });

  test("ignores a sign-in request for an app with no tile", async () => {
    serveTiles(tiles("chat", "desk"));
    renderHub();
    await openTile("Desk");
    await screen.findByTitle("Desk");

    postToHub({ type: "hub:needs-sign-in", app: "erp" });

    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(openHubApp).not.toHaveBeenCalled();
  });

  test("ignores a sign-in request for a tile on the Hub's own origin", async () => {
    serveTiles(tiles("chat", "desk"));
    renderHub();
    await openTile("Chat");
    await screen.findByTitle("Chat");

    postToHub({ type: "hub:needs-sign-in", app: "chat" });

    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(openHubApp).not.toHaveBeenCalled();
  });

  test("ignores sign-in requests from another origin", async () => {
    serveTiles(tiles("chat", "desk"));
    renderHub();
    await openTile("Desk");
    await screen.findByTitle("Desk");

    postToHub({ type: "hub:needs-sign-in", app: "desk" }, "https://evil.test");

    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(openHubApp).not.toHaveBeenCalled();
  });

  test("ignores a second sign-in request for the same app while the first link is still loading", async () => {
    serveTiles(tiles("chat", "desk"));
    let resolveLink!: (value: unknown) => void;
    vi.mocked(openHubApp).mockReturnValue(
      new Promise((resolve) => {
        resolveLink = resolve;
      }) as never,
    );
    renderHub();
    await openTile("Desk");
    await screen.findByTitle("Desk");

    postToHub({ type: "hub:needs-sign-in", app: "desk" });
    postToHub({ type: "hub:needs-sign-in", app: "desk" });

    expect(openHubApp).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Could not sign in to Desk")).toBeNull();

    // Settles the pending request so it does not resolve after the test (and its `act`) has ended.
    await act(async () => {
      resolveLink({ data: { url: "https://desk.example.test/sign-in/tok-1" } });
    });
  });

  test("stops after a second request right after a link and says so", async () => {
    serveTiles(tiles("chat", "desk"));
    vi.mocked(openHubApp).mockResolvedValue({
      data: { url: "https://desk.example.test/sign-in/tok-1" },
    } as never);
    const now = vi.spyOn(Date, "now").mockReturnValue(0);

    renderHub();
    await openTile("Desk");
    await screen.findByTitle("Desk");

    postToHub({ type: "hub:needs-sign-in", app: "desk" });
    await waitFor(() => expect(openHubApp).toHaveBeenCalledTimes(1));

    // A second request one second after the link loaded — well inside the 10 s window.
    now.mockReturnValue(1000);
    postToHub({ type: "hub:needs-sign-in", app: "desk" });

    expect(await screen.findByText("Could not sign in to Desk")).toBeTruthy();
    expect(openHubApp).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  });

  test("Try again clears the guard and asks for a fresh link", async () => {
    serveTiles(tiles("chat", "desk"));
    vi.mocked(openHubApp).mockResolvedValueOnce({
      data: { url: "https://desk.example.test/sign-in/tok-1" },
    } as never);
    const now = vi.spyOn(Date, "now").mockReturnValue(0);

    renderHub();
    await openTile("Desk");
    await screen.findByTitle("Desk");

    postToHub({ type: "hub:needs-sign-in", app: "desk" });
    await waitFor(() => expect(openHubApp).toHaveBeenCalledTimes(1));

    now.mockReturnValue(1000);
    postToHub({ type: "hub:needs-sign-in", app: "desk" });
    await screen.findByText("Could not sign in to Desk");

    vi.mocked(openHubApp).mockResolvedValueOnce({
      data: { url: "https://desk.example.test/sign-in/tok-2" },
    } as never);
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    await waitFor(() => expect(openHubApp).toHaveBeenCalledTimes(2));
    expect(screen.queryByText("Could not sign in to Desk")).toBeNull();
    await waitFor(() => {
      const frame = screen.getByTitle("Desk") as HTMLIFrameElement;
      expect(frame.src).toBe("https://desk.example.test/sign-in/tok-2");
    });
  });

  test("signs out of each open app before the Person's own session, then returns to the Hub", async () => {
    const replace = stubNavigation();
    serveTiles(tiles("chat", "desk"));
    renderHub();
    await openTile("Desk");
    await screen.findByTitle("Desk");

    await openAccountMenuAndSignOut();

    await waitFor(() => {
      const frame = screen.getByTitle("Desk") as HTMLIFrameElement;
      expect(frame.src).toBe("https://desk.example.test/hub/sign-out");
    });
    expect(signOut).not.toHaveBeenCalled();

    postToHub({ type: "hub:signed-out", app: "desk" }, "https://desk.example.test");

    await waitFor(() => expect(signOut).toHaveBeenCalled());
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login?returnTo=%2F"));
  });

  test("ends the Person's own session after 3 s even if an app never answers", async () => {
    stubNavigation();
    serveTiles(tiles("chat", "desk"));
    renderHub();
    await openTile("Desk");
    await screen.findByTitle("Desk");
    fireEvent.keyDown(screen.getByRole("button", { name: "Account" }), { key: "Enter" });
    await screen.findByText("Sign out");

    vi.useFakeTimers();
    fireEvent.click(screen.getByText("Sign out"));
    act(() => {
      vi.advanceTimersByTime(3000);
    });

    expect(signOut).toHaveBeenCalled();
  });

  test("ignores hub:signed-out from the wrong origin, and still ends by the 3 s timer", async () => {
    stubNavigation();
    serveTiles(tiles("chat", "desk"));
    renderHub();
    await openTile("Desk");
    await screen.findByTitle("Desk");
    fireEvent.keyDown(screen.getByRole("button", { name: "Account" }), { key: "Enter" });
    await screen.findByText("Sign out");

    vi.useFakeTimers();
    fireEvent.click(screen.getByText("Sign out"));

    const frame = screen.getByTitle("Desk") as HTMLIFrameElement;
    expect(frame.src).toBe("https://desk.example.test/hub/sign-out");

    act(() => {
      window.dispatchEvent(
        new MessageEvent("message", {
          data: { type: "hub:signed-out", app: "desk" },
          origin: "https://evil.test",
        }),
      );
    });
    expect(signOut).not.toHaveBeenCalled();

    act(() => {
      vi.advanceTimersByTime(3000);
    });
    expect(signOut).toHaveBeenCalled();
  });

  test("still leaves for a fresh sign-in returning to the Hub when the sign-out is refused", async () => {
    const replace = stubNavigation();
    vi.mocked(signOut).mockRejectedValueOnce(new Error("network"));
    vi.spyOn(console, "error").mockImplementation(() => {});
    serveTiles(tiles("chat"));
    renderHub();
    await screen.findByText("Chat");

    await openAccountMenuAndSignOut();

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/login?returnTo=%2F"));
  });

  test("Escape closes the drawer back to the app that was open", async () => {
    serveTiles(tiles("chat", "desk"));
    renderHub();
    await openTile("Desk");
    await screen.findByTitle("Desk");

    fireEvent.click(screen.getByRole("button", { name: "Apps" }));
    expect(screen.getByRole("heading", { name: "Test Hub" })).toBeTruthy();

    fireEvent.keyDown(window, { key: "Escape" });

    await waitFor(() => expect(screen.queryByRole("heading", { name: "Test Hub" })).toBeNull());
  });

  test("keeps the last app in the address while the drawer is open, for F5 to return to it", async () => {
    serveTiles(tiles("chat", "desk"));
    renderHub();
    await openTile("Desk");
    await screen.findByTitle("Desk");

    fireEvent.click(screen.getByRole("button", { name: "Apps" }));

    await waitFor(() => expect(window.location.hash).toBe("#desk"));
  });

  test("opens the drawer when the address names a tile the Person does not have", async () => {
    window.history.replaceState(null, "", "/#crm");
    serveTiles(tiles("chat", "desk"));

    renderHub();

    expect(await screen.findByText("Chat")).toBeTruthy();
    expect(screen.getByText("Desk")).toBeTruthy();
    expect(screen.queryByTitle("CRM")).toBeNull();
  });

  test("dismisses the Desk alert hint once Desk is opened in a new tab", async () => {
    serveTiles(tiles("chat", "desk"));
    renderHub();

    const link = await screen.findByRole("link", { name: /open desk/i });
    fireEvent.click(link);

    expect(screen.queryByText(/Turn on alerts/)).toBeNull();
  });

  test("shows a retry when the tile list fails to load", async () => {
    vi.mocked(listHubApps).mockRejectedValueOnce(new Error("network"));

    renderHub();

    expect(await screen.findByText("Could not load your apps.")).toBeTruthy();

    serveTiles(tiles("chat", "desk"));
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByText("Desk")).toBeTruthy();
  });
});
