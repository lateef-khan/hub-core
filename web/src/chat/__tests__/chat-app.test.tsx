import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { queryWrapper } from "@/shared/test/query.tsx";

import { ChatApp } from "../chat-app.tsx";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

/** The thread list as the host writes it. */
const page = {
  threads: [
    {
      remoteId: "call-1",
      status: "regular",
      externalId: null,
      title: "Belt keeps slipping",
      lastMessageAt: "2026-10-01T10:00:00Z",
      custom: null,
    },
  ],
  nextCursor: null,
};

test("the app lists the caller's threads with the signed-in fetch and names the assistant", async () => {
  const asked: { url: string; authorization: string | null }[] = [];

  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    asked.push({
      url: input instanceof Request ? new URL(input.url).pathname : String(input),
      authorization: new Headers(init?.headers).get("Authorization"),
    });

    return Promise.resolve(
      new Response(JSON.stringify(page), { headers: { "Content-Type": "application/json" } }),
    );
  });

  const { wrapper } = queryWrapper();

  render(<ChatApp assistantName="Helper" />, { wrapper });

  expect(await screen.findByText("Belt keeps slipping")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Helper" })).toBeTruthy();
  expect(asked).toContainEqual({ url: "/v1/threads", authorization: "Bearer test-token" });
});
