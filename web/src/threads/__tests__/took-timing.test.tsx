import { AssistantRuntimeProvider } from "@assistant-ui/react";
import { useAui, type AssistantClient } from "@assistant-ui/store";
import { useEffect } from "react";
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { Thread } from "@/components/assistant-ui/thread";
import { aguiReply, runStart, useScriptedAgUiRuntime } from "@/shared/test/agui.ts";
import { queryWrapper } from "@/shared/test/query.tsx";

afterEach(cleanup);

function Capture({ onClient }: { onClient: (aui: AssistantClient) => void }) {
  const aui = useAui();
  useEffect(() => {
    onClient(aui);
  }, [aui, onClient]);
  return null;
}

test("a run that has sent no word yet shows no 'took' time", async () => {
  let captured: AssistantClient | undefined;
  const { wrapper } = queryWrapper();
  const reply = aguiReply(runStart(), { open: true });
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

  await act(async () => {
    captured!.thread.composer().setText("test");
    captured!.thread.composer().send();
    await new Promise<void>((resolve) => setTimeout(resolve, 50));
  });

  expect(screen.getByText("test")).toBeTruthy();
  expect(screen.queryByText("took")).toBeNull();
});
