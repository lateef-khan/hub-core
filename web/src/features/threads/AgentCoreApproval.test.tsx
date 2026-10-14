import { Thread, type ThreadComponents } from "@/components/assistant-ui/thread";
import "@/components/assistant-ui/openui-renderer";
import { useAui } from "@assistant-ui/store";
import { AssistantRuntimeProvider } from "@assistant-ui/react";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, test } from "vitest";
import type { FetchLike } from "@/lib/apiClient";
import {
  aguiReply,
  runEnd,
  runStart,
  scriptedAgUi,
  textRun,
  useScriptedAgUiRuntime,
  type AgUiEvent,
} from "@/test/agui.ts";
import { queryWrapper } from "@/test/query.tsx";
import { useLayoutEffect } from "react";

/**
 * The approval round-trip, through the real kit: AgentCore's ask ends the run with an AG-UI
 * interrupt, which draws the kit's own Allow/Deny bar, and answering resumes the run with the
 * decision in the run's `resume`.
 */

afterEach(cleanup);

/** A run that calls `send_email` and stops to ask before running it. */
function askingRun(): AgUiEvent[] {
  return [
    ...runStart(0),
    {
      type: "TOOL_CALL_START",
      toolCallId: "c1",
      toolCallName: "send_email",
      parentMessageId: "turn-0.0",
    },
    { type: "TOOL_CALL_ARGS", toolCallId: "c1", delta: '{"to":"a@b.com"}' },
    { type: "TOOL_CALL_END", toolCallId: "c1" },
    ...runEnd(0).slice(0, 1),
    {
      type: "RUN_FINISHED",
      threadId: "thread-1",
      runId: "run-0",
      outcome: {
        type: "interrupt",
        interrupts: [{ id: "ficc_c1", reason: "tool_call", toolCallId: "c1" }],
      },
    },
  ];
}

/** Drives the thread with a scripted host and records every run body. */
function scripted(responses: Response[]) {
  return scriptedAgUi(responses);
}

type Aui = ReturnType<typeof useAui>;

const EXPANDED_COMPONENTS: ThreadComponents = {
  ToolGroup: ({ children }) => <>{children}</>,
};

function mount(fetch: FetchLike) {
  const captured: { aui?: Aui } = {};
  const { wrapper } = queryWrapper();
  function Harness() {
    const runtime = useScriptedAgUiRuntime(fetch);
    return (
      <AssistantRuntimeProvider runtime={runtime}>
        <Capture
          onAui={(aui) => {
            captured.aui = aui;
          }}
        />
        <Thread components={EXPANDED_COMPONENTS} />
      </AssistantRuntimeProvider>
    );
  }
  render(<Harness />, { wrapper });
  if (!captured.aui) throw new Error("the harness never captured its aui handle.");
  return captured.aui;
}

function Capture({ onAui }: { onAui: (aui: Aui) => void }) {
  const aui = useAui();
  useLayoutEffect(() => onAui(aui), [onAui, aui]);
  return null;
}

async function send(aui: Aui, text: string) {
  await act(async () => {
    aui.thread.composer().setText(text);
    aui.thread.composer().send();
    await new Promise<void>((resolve) => setTimeout(resolve, 0));
  });
}

describe("the approval round-trip", () => {
  test("the host's ask draws the kit's Allow/Deny bar", async () => {
    const { fetch } = scripted([aguiReply(askingRun())]);
    const aui = mount(fetch);

    await send(aui, "send it");

    expect(await screen.findByText("Allow")).toBeTruthy();
    expect(await screen.findByText("Deny")).toBeTruthy();
  });

  test("Allow resumes with an approval answer and streams the reply", async () => {
    const reply = ['t1 = TextContent("done.")', "root = Stack([t1])"].join("\n");
    const { fetch, sent } = scripted([aguiReply(askingRun()), aguiReply(textRun(reply, 1))]);
    const aui = mount(fetch);

    await send(aui, "send it");
    await screen.findByText("Allow");

    await act(async () => {
      const allow = screen.getByText("Allow");
      (allow as HTMLButtonElement).click();
      await new Promise<void>((resolve) => setTimeout(resolve, 0));
    });

    await waitFor(() => expect(screen.getByText("done.")).toBeTruthy());

    expect(sent).toHaveLength(2);
    expect(sent[1]!.resume).toEqual([
      { interruptId: "ficc_c1", status: "resolved", payload: { approved: true } },
    ]);
  });
  test("Deny answers false and the run ends", async () => {
    const reply = ['t1 = TextContent("not sent.")', "root = Stack([t1])"].join("\n");
    const { fetch, sent } = scripted([aguiReply(askingRun()), aguiReply(textRun(reply, 1))]);
    const aui = mount(fetch);

    await send(aui, "send it");
    await screen.findByText("Deny");

    await act(async () => {
      const deny = screen.getByText("Deny");
      (deny as HTMLButtonElement).click();
      await new Promise<void>((resolve) => setTimeout(resolve, 0));
    });

    await waitFor(() => expect(screen.getByText("not sent.")).toBeTruthy());
    expect(sent[1]!.resume).toMatchObject([
      { interruptId: "ficc_c1", status: "resolved", payload: { approved: false } },
    ]);
  });
});
