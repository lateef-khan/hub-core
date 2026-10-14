import { describe, expect, it } from "vitest";

import { runFetch } from "../run-fetch";
import { shapeRun } from "../utils/shape-run.util";
import { TimeZoneHeader } from "../run-request.constant";

/**
 * How a run leaves for AgentCore's AG-UI endpoint: AgentCore's design (D8, D24) reads
 * `forwardedProps.agentcore = { message_id, parent_id }` and only the newest message.
 */

const thread = [
  { id: "u1", role: "user", content: "the belt slips" },
  { id: "turn-0.0", role: "assistant", content: "Tighten it." },
  { id: "u2", role: "user", content: "how tight?" },
];

describe("shapeRun", () => {
  it("names the newest user message and the message before it", () => {
    const run = shapeRun({ threadId: "main", messages: thread }, "conv-1");

    expect(run.forwardedProps).toEqual({ agentcore: { message_id: "u2", parent_id: "turn-0.0" } });
  });

  it("names a null parent for the first message of a thread", () => {
    const run = shapeRun({ messages: [thread[0]!] }, "conv-1");

    expect(run.forwardedProps).toEqual({ agentcore: { message_id: "u1", parent_id: null } });
  });

  it("sends only the newest message, under the host's thread id", () => {
    const run = shapeRun({ threadId: "main", messages: thread }, "conv-1");

    expect(run.threadId).toBe("conv-1");
    expect(run.messages).toEqual([thread[2]]);
  });

  it("names no anchor on a run that answers an approval", () => {
    const run = shapeRun(
      { messages: thread.slice(0, 2), resume: [{ interruptId: "ficc_c1", status: "resolved" }] },
      "conv-1",
    );

    expect(run.forwardedProps).toBeUndefined();
    expect(run.messages).toEqual([thread[1]]);
  });

  it("names no anchor when the caller turns it off", () => {
    const run = shapeRun({ messages: [thread[0]!] }, "cw_1", false);

    expect(run.forwardedProps).toBeUndefined();
  });
});

describe("runFetch", () => {
  it("sends the shaped body with the time zone and the caller's headers", async () => {
    let seen: { body: unknown; headers: Headers } | undefined;
    const fetch = runFetch(
      async (_url, init) => {
        seen = { body: JSON.parse(String(init?.body)), headers: new Headers(init?.headers) };
        return new Response(null);
      },
      async () => "conv-1",
      { headers: { "X-Chatwoot-Conversation": "27" } },
    );

    await fetch("/v1/chat/agui", { method: "POST", body: JSON.stringify({ messages: thread }) });

    expect((seen!.body as { threadId: string }).threadId).toBe("conv-1");
    expect(seen!.headers.get("X-Chatwoot-Conversation")).toBe("27");
    expect(seen!.headers.get(TimeZoneHeader)).toBe(
      Intl.DateTimeFormat().resolvedOptions().timeZone,
    );
  });
});
