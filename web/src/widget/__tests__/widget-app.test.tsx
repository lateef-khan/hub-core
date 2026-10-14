import { render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { WidgetApp } from "../widget-app";

/*
 * A returning Visitor keeps the chat. A browser that stored its key under an older entry
 * name, such as `old.visitor`, still resumes: the widget reads that entry and sends the stored id
 * in the header the host was told to read.
 */

let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
  localStorage.clear();
  fetchMock = vi.fn(async () => new Response("{}", { status: 503 }));
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function sentHeader(name: string): string | null {
  const init = fetchMock.mock.calls[0]?.[1] as RequestInit | undefined;
  return new Headers(init?.headers).get(name);
}

describe("WidgetApp", () => {
  it("sends the id already stored under the configured key, in the configured header", async () => {
    localStorage.setItem("old.visitor", "returningVisitor42");

    render(<WidgetApp welcome="Hello" visitorKey="old.visitor" visitorHeader="X-Old-Visitor" />);

    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(sentHeader("X-Old-Visitor")).toBe("returningVisitor42");
    expect(localStorage.getItem("old.visitor")).toBe("returningVisitor42");
  });

  it("sends the id under hub.visitor in X-Hub-Visitor when no props are given", async () => {
    localStorage.setItem("hub.visitor", "defaultVisitor7");

    render(<WidgetApp welcome="Hello" />);

    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(sentHeader("X-Hub-Visitor")).toBe("defaultVisitor7");
  });
});
