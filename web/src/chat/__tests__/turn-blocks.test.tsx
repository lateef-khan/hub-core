import {
  AssistantRuntimeProvider,
  useExternalStoreRuntime,
  type ThreadMessageLike,
} from "@assistant-ui/react";
import { useAui, type AssistantClient } from "@assistant-ui/store";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { useLayoutEffect } from "react";
import { afterEach, describe, expect, test } from "vitest";

import { Thread } from "@/components/assistant-ui/thread";
import "@/components/assistant-ui/openui-renderer";
import type { FetchLike } from "@/shared/types/fetch-like.type";
import {
  aguiReply,
  runEnd,
  runStart,
  scriptedAgUi,
  useScriptedAgUiRuntime,
  words,
} from "@/shared/test/agui.ts";
import { queryWrapper } from "@/shared/test/query.tsx";

/**
 * AgentCore sends a turn as one AG-UI message per block of words (`turn-{k}.{n}`, decision D16 of
 * its AG-UI design): words that start again after a tool call open the next block. The thread
 * reads them as one answer, with one action bar under its last block.
 */

afterEach(cleanup);

function Capture({ onAui }: { onAui: (aui: AssistantClient) => void }) {
  const aui = useAui();
  useLayoutEffect(() => {
    onAui(aui);
  }, [onAui, aui]);
  return null;
}

function mount(fetch: FetchLike) {
  const captured: { aui?: AssistantClient } = {};
  function Harness() {
    const runtime = useScriptedAgUiRuntime(fetch);
    return (
      <AssistantRuntimeProvider runtime={runtime}>
        <Capture
          onAui={(aui) => {
            captured.aui = aui;
          }}
        />
        <Thread />
      </AssistantRuntimeProvider>
    );
  }
  render(<Harness />, { wrapper: queryWrapper().wrapper });
  return captured.aui!;
}

describe("a turn of several blocks", () => {
  test("shows one action bar, under its last block", async () => {
    const { fetch } = scriptedAgUi([
      aguiReply([
        ...runStart(),
        ...words("Looking it up.", 0, 0),
        {
          type: "TOOL_CALL_START",
          toolCallId: "c1",
          toolCallName: "get_unit",
          parentMessageId: "turn-0.0",
        },
        { type: "TOOL_CALL_ARGS", toolCallId: "c1", delta: "{}" },
        { type: "TOOL_CALL_END", toolCallId: "c1" },
        { type: "TOOL_CALL_RESULT", messageId: "r1", toolCallId: "c1", content: '"ok"' },
        ...words("It is under warranty.", 0, 1),
        ...runEnd(),
      ]),
    ]);
    const aui = mount(fetch);

    await act(async () => {
      aui.thread.composer().setText("is it covered?");
      aui.thread.composer().send();
    });

    await screen.findByText("It is under warranty.");
    await waitFor(() =>
      expect(document.querySelectorAll("[data-slot=aui_assistant-message-footer]")).toHaveLength(1),
    );
  });
});

describe("an answer followed by the desk's own rows", () => {
  function Desk({ messages }: { messages: readonly ThreadMessageLike[] }) {
    const runtime = useExternalStoreRuntime<ThreadMessageLike>({
      messages,
      onNew: async () => {},
      convertMessage: (message) => message,
    });
    return (
      <AssistantRuntimeProvider runtime={runtime}>
        <Thread />
      </AssistantRuntimeProvider>
    );
  }

  test("keeps the answer's action bar when a staff reply or a host note comes next", async () => {
    const messages: ThreadMessageLike[] = [
      { id: "u1", role: "user", content: "is it covered?" },
      { id: "turn-0.0", role: "assistant", content: "It is under warranty." },
      {
        id: "cw-7",
        role: "assistant",
        content: "Dana joined the chat.",
        metadata: { custom: { speaker: { kind: "system", name: "" } } },
      },
      { id: "u2", role: "user", content: "thanks" },
      { id: "turn-1.0", role: "assistant", content: "Glad to help." },
      {
        id: "cw-9",
        role: "assistant",
        content: "Anything else?",
        metadata: { custom: { speaker: { kind: "human", name: "Dana" } } },
      },
    ];
    render(<Desk messages={messages} />, { wrapper: queryWrapper().wrapper });

    await screen.findByText("Anything else?");
    const footers = Array.from(
      document.querySelectorAll("[data-slot=aui_assistant-message-footer]"),
    );
    const answers = ["It is under warranty.", "Glad to help."].map((text) =>
      screen.getByText(text).closest("[data-slot=aui_assistant-message-root]"),
    );
    for (const answer of answers) {
      expect(footers.some((footer) => answer?.contains(footer))).toBe(true);
    }
  });
});
