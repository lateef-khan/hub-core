import { describe, expect, it } from "vitest";

import { isUntimed, pageOfTurns } from "../utils/turns.util";
import { readTurns } from "../read-turns";
import type { WireTurnsPage } from "../types/wire-turns-page.type";

/** Page 1 of the paging run recorded in AgentCore PR 41 (S6), cut to its first turn. */
const recorded: WireTurnsPage = {
  messages: [
    { id: "u-r5", role: "user", content: [{ type: "text", text: "msg 5" }], attachments: [] },
    {
      id: "turn-3",
      role: "assistant",
      content: [{ type: "text", text: "seen it" }],
      status: { type: "complete", reason: "unknown" },
    },
  ],
  nextCursor: "3",
};

describe("pageOfTurns", () => {
  it("chains the page into one branch, its newest message the head", () => {
    const { repository } = pageOfTurns(recorded);

    expect(repository.headId).toBe("turn-3");
    expect(repository.messages.map((item) => [item.parentId, item.message.id])).toEqual([
      [null, "u-r5"],
      ["u-r5", "turn-3"],
    ]);
  });

  it("hands back the cursor for the page before, and null at the thread's start", () => {
    expect(pageOfTurns(recorded).nextCursor).toBe("3");
    expect(pageOfTurns({ messages: [], nextCursor: null }).nextCursor).toBeNull();
  });

  it("marks every message it read as having no time", () => {
    const { repository } = pageOfTurns(recorded);

    expect(repository.messages.every((item) => isUntimed(item.message))).toBe(true);
  });
});

describe("readTurns", () => {
  it("asks for the newest page with no cursor, and an older one with it", async () => {
    const asked: string[] = [];
    const send = async (url: RequestInfo | URL) => {
      asked.push(String(url));
      return new Response(JSON.stringify({ messages: [], nextCursor: null }));
    };

    await readTurns(send, "conv 1");
    await readTurns(send, "conv 1", "3");

    expect(asked).toEqual([
      "/agui/threads/conv%201/turns",
      "/agui/threads/conv%201/turns?before=3",
    ]);
  });

  it("throws the host's refusal", async () => {
    const send = async () => new Response(null, { status: 404 });

    await expect(readTurns(send, "conv-1")).rejects.toMatchObject({ status: 404 });
  });
});
