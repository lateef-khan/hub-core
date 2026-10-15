import {
  AssistantRuntimeProvider,
  useExternalStoreRuntime,
  type ThreadMessage,
} from "@assistant-ui/react";
import { useAui, type AssistantClient } from "@assistant-ui/store";
import { useEffect } from "react";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { Thread } from "@/components/assistant-ui/thread";
import "@/components/assistant-ui/openui-renderer";
import { pageOfTurns } from "@/shared/utils/turns.util";
import { aguiReply, runEnd, runStart, useScriptedAgUiRuntime, words } from "@/shared/test/agui.ts";
import { queryWrapper } from "@/shared/test/query.tsx";

/**
 * Files of a thread, from the model's `sandbox:` link to what a click or a drawn picture asks the
 * host for. The host is a scripted `fetch`, so the route and its answer are the real wire.
 */

const Minted = "https://blobs.test/conv_1/rows.csv?ttl=60";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const card = (words: string) => `t1 = TextContent(${JSON.stringify(words)})\nroot = Card([t1])`;

/** A file's door, as AgentCore hands it over. */
const door = (thread: string, name: string) =>
  `http://localhost/agui/threads/${thread}/files/${name}`;

/** One run that answers `program` and publishes `file`, the way AgentCore's AG-UI endpoint does. */
function turn(program: string, file: { name: string; media_type: string; length: number }) {
  return aguiReply([
    ...runStart(),
    ...words(program),
    {
      type: "CUSTOM",
      name: "agentcore_file",
      value: { ...file, ref: door("thread-1", file.name) },
    },
    ...runEnd(),
  ]);
}

/** The harness has no thread list, so the thread's id is a local one; only the shape of the path is the host's. */
const paths = (calls: Calls) => calls.map((call) => new URL(call.url).pathname);

type Calls = { url: string; headers: Headers }[];

function host(answer: (url: URL) => Response) {
  const calls: Calls = [];
  const fetch = (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), window.location.href);
    calls.push({ url: url.href, headers: new Headers(init?.headers) });
    return Promise.resolve(answer(url));
  };
  vi.stubGlobal("fetch", fetch);
  return calls;
}

function Capture({ onClient }: { onClient: (aui: AssistantClient) => void }) {
  const aui = useAui();
  useEffect(() => {
    onClient(aui);
  }, [aui, onClient]);
  return null;
}

function mount(reply: Response) {
  let captured: AssistantClient | undefined;
  const { wrapper } = queryWrapper();
  function Harness() {
    const runtime = useScriptedAgUiRuntime(() => Promise.resolve(reply));
    return (
      <AssistantRuntimeProvider runtime={runtime}>
        <Capture onClient={(aui) => (captured = aui)} />
        <Thread />
      </AssistantRuntimeProvider>
    );
  }
  render(<Harness />, { wrapper });
  return captured!;
}

async function send(aui: AssistantClient) {
  await act(async () => {
    aui.thread.composer().setText("get the rows");
    aui.thread.composer().send();
    await new Promise<void>((resolve) => setTimeout(resolve, 0));
  });
}

const linkAnswer = () =>
  new Response(JSON.stringify({ url: Minted }), {
    headers: { "Content-Type": "application/json" },
  });

describe("file links", () => {
  let tab: { location: { href: string }; opener: unknown; close: () => void };

  beforeEach(() => {
    tab = { location: { href: "" }, opener: {}, close: vi.fn() };
    vi.spyOn(window, "open").mockReturnValue(tab as unknown as Window);
  });

  test("a click on a kept file's link asks the host for a link and opens it in the tab it opened first", async () => {
    const calls = host(linkAnswer);
    const aui = mount(
      turn(card("Here are the [rows](sandbox:/mnt/data/rows.csv)."), {
        name: "rows.csv",
        media_type: "text/csv",
        length: 8,
      }),
    );
    await send(aui);

    const link = await screen.findByRole("link", { name: "rows" });
    await act(async () => {
      link.click();
    });

    await waitFor(() => expect(tab.location.href).toBe(Minted));
    expect(paths(calls)).toEqual([
      expect.stringMatching(/^\/agui\/threads\/[^/]+\/files\/rows.csv\/link$/),
    ]);
    expect(calls[0]!.headers.get("Authorization")).toBe("Bearer test-token");
    expect(tab.opener).toBeNull();
  });

  test("a download row opens the file the same way", async () => {
    const calls = host(linkAnswer);
    const aui = mount(turn(card("Done."), { name: "rows.csv", media_type: "text/csv", length: 8 }));
    await send(aui);

    const row = (await screen.findByText("rows.csv")).closest("[data-slot=file-root]")!;
    await act(async () => {
      row.querySelector<HTMLAnchorElement>("a")!.click();
    });

    await waitFor(() => expect(tab.location.href).toBe(Minted));
    expect(calls).toHaveLength(1);
  });

  test("a refused click closes the blank tab and says so", async () => {
    host(() => new Response(null, { status: 404 }));
    const aui = mount(
      turn(card("Here are the [rows](sandbox:/mnt/data/rows.csv)."), {
        name: "rows.csv",
        media_type: "text/csv",
        length: 8,
      }),
    );
    await send(aui);

    await act(async () => {
      (await screen.findByRole("link", { name: "rows" })).click();
    });

    expect((await screen.findByRole("alert")).textContent).toBe(
      "That file is no longer available.",
    );
    expect(tab.close).toHaveBeenCalled();
    expect(tab.location.href).toBe("");
  });

  test("a markdown picture asks the host for its link when it is drawn", async () => {
    const calls = host(() => linkAnswer());
    const aui = mount(
      turn("![chart](sandbox:/mnt/data/chart.png)", {
        name: "chart.png",
        media_type: "image/png",
        length: 10,
      }),
    );
    await send(aui);

    await waitFor(() => expect(document.querySelector("img")?.getAttribute("src")).toBe(Minted));
    expect(paths(calls)).toEqual([
      expect.stringMatching(/^\/agui\/threads\/[^/]+\/files\/chart.png\/link$/),
    ]);
  });

  test("a markdown picture and its file frame draw one picture", async () => {
    host(linkAnswer);
    const aui = mount(
      turn("![chart](sandbox:/mnt/data/chart.png)", {
        name: "chart.png",
        media_type: "image/png",
        length: 10,
      }),
    );
    await send(aui);

    await waitFor(() => expect(document.querySelector("img")).not.toBeNull());
    expect(document.querySelectorAll("img")).toHaveLength(1);
  });

  test("a picture that names no plain file draws nothing and asks for nothing", async () => {
    const calls = host(linkAnswer);
    const aui = mount(
      turn("![x](#file/..%2Fchart.png)", {
        name: "chart.png",
        media_type: "image/png",
        length: 10,
      }),
    );
    await send(aui);

    await screen.findByText("get the rows");
    await act(async () => {
      await new Promise<void>((resolve) => setTimeout(resolve, 50));
    });
    expect(document.querySelectorAll("img")).toHaveLength(0);
    expect(calls).toEqual([]);
  });

  test("an OpenUrl action on a sandbox link opens the file", async () => {
    const calls = host(linkAnswer);
    const aui = mount(
      turn(
        [
          'btn = Button("Get rows", Action([@OpenUrl("sandbox:/rows.csv")]))',
          "grp = Buttons([btn])",
          "root = Card([grp])",
        ].join("\n"),
        { name: "rows.csv", media_type: "text/csv", length: 8 },
      ),
    );
    await send(aui);

    await act(async () => {
      (await screen.findByRole("button", { name: "Get rows" })).click();
    });

    await waitFor(() => expect(tab.location.href).toBe(Minted));
    expect(paths(calls)).toEqual([expect.stringMatching(/\/files\/rows\.csv\/link$/)]);
  });

  test("an OpenUI image block with a sandbox source draws the minted link", async () => {
    host(linkAnswer);
    const aui = mount(
      turn(['img = ImageBlock("sandbox:/chart.png", "chart")', "root = Card([img])"].join("\n"), {
        name: "chart.png",
        media_type: "image/png",
        length: 10,
      }),
    );
    await send(aui);

    await waitFor(() => expect(document.querySelector("img")?.getAttribute("src")).toBe(Minted));
    expect(document.querySelectorAll("img")).toHaveLength(1);
  });

  test("an OpenUI list item's picture draws the minted link", async () => {
    host(linkAnswer);
    const aui = mount(
      turn(
        [
          'li = ListItem("Chart", "monthly", {src: "sandbox:/chart.png", alt: "chart"})',
          'lb = ListBlock([li], "image")',
          "root = Card([lb])",
        ].join("\n"),
        { name: "chart.png", media_type: "image/png", length: 10 },
      ),
    );
    await send(aui);

    await waitFor(() => expect(document.querySelector("img")?.getAttribute("src")).toBe(Minted));
    expect(document.querySelectorAll("img")).toHaveLength(1);
  });

  test("a link that names no plain file never asks the host", async () => {
    const calls = host(linkAnswer);
    const aui = mount(
      turn(card("Try [this](#file/..%2Fother%2Frows.csv)."), {
        name: "rows.csv",
        media_type: "text/csv",
        length: 8,
      }),
    );
    await send(aui);

    await act(async () => {
      (await screen.findByRole("link", { name: "this" })).click();
    });

    expect(calls).toEqual([]);
    expect(window.open).not.toHaveBeenCalled();
  });

  test("a blocked tab says so and sends the page nowhere", async () => {
    const calls = host(linkAnswer);
    vi.mocked(window.open).mockReturnValue(null);
    const aui = mount(
      turn(card("Here are the [rows](sandbox:/mnt/data/rows.csv)."), {
        name: "rows.csv",
        media_type: "text/csv",
        length: 8,
      }),
    );
    await send(aui);

    await act(async () => {
      (await screen.findByRole("link", { name: "rows" })).click();
    });

    expect((await screen.findByRole("alert")).textContent).toContain("Allow pop-ups");
    expect(calls).toEqual([]);
  });

  test("a later successful open clears the error", async () => {
    let answer = () => new Response(null, { status: 404 });
    host(() => answer());
    const aui = mount(
      turn(card("Here are the [rows](sandbox:/mnt/data/rows.csv)."), {
        name: "rows.csv",
        media_type: "text/csv",
        length: 8,
      }),
    );
    await send(aui);
    const link = await screen.findByRole("link", { name: "rows" });

    await act(async () => link.click());
    await screen.findByRole("alert");

    answer = linkAnswer;
    await act(async () => link.click());

    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  });

  test("a middle click opens the file too", async () => {
    host(linkAnswer);
    const aui = mount(
      turn(card("Here are the [rows](sandbox:/mnt/data/rows.csv)."), {
        name: "rows.csv",
        media_type: "text/csv",
        length: 8,
      }),
    );
    await send(aui);

    const link = await screen.findByRole("link", { name: "rows" });
    await act(async () => {
      link.dispatchEvent(new MouseEvent("auxclick", { bubbles: true, button: 1 }));
    });

    await waitFor(() => expect(tab.location.href).toBe(Minted));
  });
});

describe("file links after a history reload", () => {
  /** Mounts a restored thread whose one assistant message holds `text` and one kept file. */
  function restored(text: string, file: { name: string; mediaType: string; length: number }) {
    const { repository } = pageOfTurns({
      messages: [
        {
          id: "turn-0",
          role: "assistant",
          content: [
            { type: "text", text },
            {
              type: "file",
              data: door("conv_9", file.name),
              mimeType: file.mediaType,
              filename: file.name,
            },
          ],
          status: { type: "complete", reason: "unknown" },
        },
      ],
      nextCursor: null,
    });
    const messages = repository.messages;

    function Harness() {
      const runtime = useExternalStoreRuntime({
        messages: messages.map((item): ThreadMessage => item.message),
        convertMessage: (message) => message,
        onNew: () => Promise.resolve(),
        adapters: {
          threadList: {
            threadId: "conv_9",
            threads: [{ status: "regular", id: "conv_9", remoteId: "conv_9" }],
          },
        },
      });
      return (
        <AssistantRuntimeProvider runtime={runtime}>
          <Thread />
        </AssistantRuntimeProvider>
      );
    }
    render(<Harness />, { wrapper: queryWrapper().wrapper });
  }

  test("a click asks for the file under the thread's own id", async () => {
    const tab = { location: { href: "" }, opener: {}, close: vi.fn() };
    vi.spyOn(window, "open").mockReturnValue(tab as unknown as Window);
    const calls = host(linkAnswer);
    restored(card("See [rows](sandbox:/rows.csv)"), {
      name: "rows.csv",
      mediaType: "text/csv",
      length: 8,
    });

    await act(async () => {
      (await screen.findByRole("link", { name: "rows" })).click();
    });

    await waitFor(() => expect(tab.location.href).toBe(Minted));
    expect(paths(calls)).toEqual(["/agui/threads/conv_9/files/rows.csv/link"]);
  });

  test("a picture and its file part draw one picture", async () => {
    const calls = host(linkAnswer);
    restored("![chart](sandbox:/chart.png)", {
      name: "chart.png",
      mediaType: "image/png",
      length: 10,
    });

    await waitFor(() => expect(document.querySelector("img")?.getAttribute("src")).toBe(Minted));
    expect(document.querySelectorAll("img")).toHaveLength(1);
    expect(paths(calls)).toEqual(["/agui/threads/conv_9/files/chart.png/link"]);
  });
});
