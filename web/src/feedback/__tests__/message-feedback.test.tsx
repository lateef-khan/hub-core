import { AssistantRuntimeProvider, type ThreadMessage } from "@assistant-ui/react";
import { useAui, type AssistantClient } from "@assistant-ui/store";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, expect, test, vi } from "vitest";

import { Thread } from "@/components/assistant-ui/thread";
import { aguiReply, runEnd, runStart, useScriptedAgUiRuntime, words } from "@/shared/test/agui.ts";
import { queryWrapper } from "@/shared/test/query.tsx";

import { FeedbackProvider } from "../components/feedback-provider";
import { createFeedbackSink } from "../feedback-sink";
import { answerOf } from "../utils/answer-of.util";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const settings = {
  noteMaxLength: 1000,
  reasonMaxLength: 60,
  maxReasons: 8,
  questionMaxLength: 8000,
  answerMaxLength: 32000,
  maxSources: 50,
  sourceTextMaxLength: 400,
};

type Sent = { method: string; path: string; body: unknown };

/** A host that keeps votes (or, with `keeps` false, maps no feedback route), and what it was sent. */
function stubHost({ keeps = true, votes = [] as object[] } = {}) {
  const sent: Sent[] = [];

  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    const request =
      input instanceof Request ? input : new Request(new URL(String(input), "http://host"), init);
    const path = new URL(request.url).pathname;
    const body = request.body ? ((await request.json()) as unknown) : undefined;
    sent.push({ method: request.method, path, body });

    if (!keeps) return new Response(null, { status: 404 });
    if (path === "/v1/feedback") return Response.json(settings);
    if (request.method === "GET") return Response.json({ votes });
    return new Response(null, { status: 204 });
  });

  return sent;
}

function Capture({ onClient }: { onClient: (aui: AssistantClient) => void }) {
  const aui = useAui();
  useEffect(() => {
    onClient(aui);
  }, [aui, onClient]);
  return null;
}

/** The chat on one thread, in which the Person has asked "Which belt fits the F63?" and the Agent has answered. */
async function answered({ feedback = true } = {}) {
  let captured: AssistantClient | undefined;
  const sink = createFeedbackSink();
  const { wrapper } = queryWrapper();
  const reply = aguiReply([
    ...runStart(),
    ...words("Use belt 123."),
    {
      type: "CUSTOM",
      name: "agentcore_source",
      value: { id: "k-1", source_type: "document", title: "F63 service manual", locator: "p.27" },
    },
    ...runEnd(),
  ]);

  function Harness() {
    const runtime = useScriptedAgUiRuntime(() => Promise.resolve(reply), undefined, sink.adapter);
    return (
      <AssistantRuntimeProvider runtime={runtime}>
        <Capture onClient={(aui) => (captured = aui)} />
        {feedback ? (
          <FeedbackProvider sink={sink}>
            <Thread />
          </FeedbackProvider>
        ) : (
          <Thread />
        )}
      </AssistantRuntimeProvider>
    );
  }
  render(<Harness />, { wrapper });

  await act(async () => {
    captured!.thread.composer().setText("Which belt fits the F63?");
    captured!.thread.composer().send();
  });
  await screen.findByText("Use belt 123.");
  return captured!;
}

test("a host that keeps votes gets the thumbs under the answer", async () => {
  stubHost();
  await answered();

  expect(await screen.findByRole("button", { name: "Good answer" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Bad answer" })).toBeTruthy();
});

test("a host that keeps no votes gets no thumbs", async () => {
  stubHost({ keeps: false });
  await answered();

  await waitFor(() => expect(screen.getByRole("button", { name: "Copy" })).toBeTruthy());
  expect(screen.queryByRole("button", { name: "Good answer" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Bad answer" })).toBeNull();
});

test("a chat with no feedback provider draws no thumbs", async () => {
  stubHost();
  await answered({ feedback: false });

  await waitFor(() => expect(screen.getByRole("button", { name: "Copy" })).toBeTruthy());
  expect(screen.queryByRole("button", { name: "Good answer" })).toBeNull();
});

test("a press goes through assistant-ui's own feedback, and changing thumbs replaces the vote", async () => {
  const sent = stubHost();
  const aui = await answered();

  fireEvent.click(await screen.findByRole("button", { name: "Good answer" }));

  await waitFor(() => expect(sent.filter((s) => s.method === "PUT")).toHaveLength(1));
  const last = aui.thread().getState().messages.at(-1)!;
  expect(last.metadata.submittedFeedback?.type).toBe("positive");
  expect(screen.getByRole("button", { name: "Good answer" }).getAttribute("aria-pressed")).toBe(
    "true",
  );

  fireEvent.click(screen.getByRole("button", { name: "Bad answer" }));

  await waitFor(() => expect(sent.filter((s) => s.method === "PUT")).toHaveLength(2));
  expect(sent.filter((s) => s.method === "PUT")[1]!.body).toMatchObject({ rating: "down" });
  expect(sent.filter((s) => s.method === "PUT")[1]!.path).toBe(
    sent.filter((s) => s.method === "PUT")[0]!.path,
  );
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Good answer" }).getAttribute("aria-pressed")).toBe(
      "false",
    ),
  );
  expect(screen.getByRole("button", { name: "Bad answer" }).getAttribute("aria-pressed")).toBe(
    "true",
  );
});

test("a thumbs down sends the question, the answer and its sources, then the reasons; pressing it again takes it back", async () => {
  const sent = stubHost();
  await answered();

  fireEvent.click(await screen.findByRole("button", { name: "Bad answer" }));

  await waitFor(() => expect(sent.filter((s) => s.method === "PUT")).toHaveLength(1));
  const put = sent.find((s) => s.method === "PUT")!.path;
  expect(put).toMatch(/^\/v1\/threads\/thread-1\/feedback\/turn-0-/);
  expect(sent.find((s) => s.method === "PUT")).toEqual({
    method: "PUT",
    path: put,
    body: {
      rating: "down",
      reasons: [],
      note: null,
      question: "Which belt fits the F63?",
      answer: "Use belt 123.",
      sources: [{ title: "F63 service manual", locator: "p.27" }],
    },
  });

  fireEvent.click(await screen.findByRole("button", { name: "Wrong part" }));
  fireEvent.change(screen.getByLabelText("Tell us more"), {
    target: { value: "It is the 6mm belt" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));

  await waitFor(() => expect(sent.filter((s) => s.method === "PUT")).toHaveLength(2));
  expect(sent.filter((s) => s.method === "PUT")[1]!.body).toMatchObject({
    rating: "down",
    reasons: ["Wrong part"],
    note: "It is the 6mm belt",
  });

  fireEvent.click(screen.getByRole("button", { name: "Bad answer" }));

  await waitFor(() =>
    expect(sent.at(-1)).toEqual({ method: "DELETE", path: put, body: undefined }),
  );
});

test("emptying the details of a thumbs down and sending saves the vote with no reasons and no note", async () => {
  const sent = stubHost();
  await answered();

  fireEvent.click(await screen.findByRole("button", { name: "Bad answer" }));
  fireEvent.click(await screen.findByRole("button", { name: "Wrong part" }));
  fireEvent.change(screen.getByLabelText("Tell us more"), {
    target: { value: "It is the 6mm belt" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await waitFor(() => expect(sent.filter((s) => s.method === "PUT")).toHaveLength(2));

  fireEvent.click(await screen.findByRole("button", { name: "Edit details" }));
  fireEvent.click(await screen.findByRole("button", { name: "Wrong part" }));
  fireEvent.change(screen.getByLabelText("Tell us more"), { target: { value: "" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));

  await waitFor(() => expect(sent.filter((s) => s.method === "PUT")).toHaveLength(3));
  expect(sent.filter((s) => s.method === "PUT")[2]!.body).toMatchObject({
    rating: "down",
    reasons: [],
    note: null,
  });
  expect(await screen.findByRole("button", { name: "Add details" })).toBeTruthy();
});

test("a vote given before shows as chosen when the thread is opened again", async () => {
  const history = [
    { id: "u-0", role: "user", content: [{ type: "text", text: "Which belt fits the F63?" }] },
    { id: "turn-0", role: "assistant", content: [{ type: "text", text: "Use belt 123." }] },
  ] as unknown as ThreadMessage[];
  const messageId = answerOf(history, "turn-0")!.answerId;
  stubHost({ votes: [{ messageId, rating: "up", reasons: [], note: null }] });
  await answered();

  const up = await screen.findByRole("button", { name: "Good answer" });
  await waitFor(() => expect(up.getAttribute("aria-pressed")).toBe("true"));
});
