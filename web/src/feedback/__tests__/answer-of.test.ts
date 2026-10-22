import type { ThreadMessage } from "@assistant-ui/react";
import { expect, test } from "vitest";

import { answerOf } from "../utils/answer-of.util";

const user = (id: string, text: string) =>
  ({ id, role: "user", content: [{ type: "text", text }] }) as unknown as ThreadMessage;

const assistant = (id: string, ...content: object[]) =>
  ({ id, role: "assistant", content }) as unknown as ThreadMessage;

const text = (words: string) => ({ type: "text", text: words });

const knowledge = (id: string, title: string, locator: string) => ({
  type: "data",
  name: "agentcore_source",
  data: { id, source_type: "document", title, locator, origin: "knowledge" },
});

test("an answer in two blocks of one turn is read as one: both blocks' words and sources", () => {
  const messages = [
    user("u-0", "Which belt fits the F63?"),
    assistant(
      "turn-0.0",
      text("Let me check the manual."),
      knowledge("k-1", "F63 service manual", "p.27"),
    ),
    assistant(
      "turn-0.1",
      text("Use belt 123."),
      knowledge("k-1", "F63 service manual", "p.27"),
      knowledge("k-2", "Parts list", "row 4"),
    ),
  ];

  expect(answerOf(messages, "turn-0.1")).toEqual({
    answerId: expect.stringMatching(/^turn-0-/),
    question: "Which belt fits the F63?",
    answer: "Let me check the manual.\n\nUse belt 123.",
    sources: [
      { title: "F63 service manual", locator: "p.27" },
      { title: "Parts list", locator: "row 4" },
    ],
  });
});

test("the question is the newest thing said before the turn, and an earlier turn is not part of the answer", () => {
  const messages = [
    user("u-0", "Hello"),
    assistant("turn-0.0", text("Hi.")),
    user("u-1", "And the deck?"),
    assistant("turn-1.0", text("Check the deck.")),
  ];

  expect(answerOf(messages, "turn-1.0")).toMatchObject({
    answerId: expect.stringMatching(/^turn-1-/),
    question: "And the deck?",
    answer: "Check the deck.",
    sources: [],
  });
});

test("a message that is not a turn's block is named by its own id", () => {
  const messages = [user("u-0", "Hello"), assistant("staff-reply-9", text("Hi."))];

  expect(answerOf(messages, "staff-reply-9")?.answerId).toMatch(/^staff-reply-9-/);
});

test("a Try again that answers under the same turn index is a different answer, so it shares no vote", () => {
  const first = [
    user("u-0", "Which belt fits the F63?"),
    assistant("turn-2.0", text("Use belt 123.")),
  ];
  const again = [
    user("u-0", "Which belt fits the F63?"),
    assistant("turn-2.0", text("Use belt 456.")),
  ];

  expect(answerOf(first, "turn-2.0")!.answerId).not.toBe(answerOf(again, "turn-2.0")!.answerId);
});

test("an answer read back from history is named as it was while it streamed, so its vote shows again", () => {
  const live = [
    user("u-0", "Which belt fits the F63?"),
    assistant("turn-0.0", text("Let me check the manual.")),
    assistant("turn-0.1", text("Use belt 123.")),
  ];
  const history = [
    user("u-0", "Which belt fits the F63?"),
    assistant("turn-0", text("Let me check the manual."), text("Use belt 123.")),
  ];

  expect(answerOf(history, "turn-0")!.answerId).toBe(answerOf(live, "turn-0.1")!.answerId);
});

test("a message the thread does not hold has no answer", () => {
  expect(answerOf([user("u-0", "Hello")], "turn-0.0")).toBeNull();
});

test("an answer whose words around a tool call carry stray whitespace is named the same live and from history", () => {
  const call = {
    type: "tool-call",
    toolCallId: "c-1",
    toolName: "search",
    args: {},
    argsText: "{}",
  };
  const live = [
    user("u-0", "Which belt fits the F63?"),
    assistant("turn-0.0", text("Let me check the manual.\n"), call),
    assistant("turn-0.1", text("Use belt 123.")),
  ];
  const history = [
    user("u-0", "Which belt fits the F63?"),
    assistant("turn-0", text("Let me check the manual.\n"), call, text(""), text("Use belt 123.")),
  ];

  expect(answerOf(history, "turn-0")).toEqual(answerOf(live, "turn-0.1"));
  expect(answerOf(history, "turn-0")!.answer).toBe("Let me check the manual.\n\nUse belt 123.");
});
