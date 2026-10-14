import { HttpAgent } from "@ag-ui/client";
import type { AttachmentAdapter } from "@assistant-ui/react";
import { useAgUiRuntime } from "@assistant-ui/react-ag-ui";
import { useMemo } from "react";

import type { FetchLike } from "@/lib/apiClient";

/**
 * A scripted AgentCore AG-UI endpoint, for tests that drive the real `@assistant-ui/react-ag-ui`
 * runtime through `@ag-ui/client`'s `HttpAgent`.
 */

/** One AG-UI event as AgentCore writes it. */
export type AgUiEvent = { readonly type: string; readonly [key: string]: unknown };

/**
 * A run's answer as an SSE stream, one `data:` line per event.
 *
 * @param events The events, in order.
 * @param open Leaves the stream open after the last event, for a turn that is still running.
 */
export function aguiReply(events: readonly AgUiEvent[], { open = false } = {}): Response {
    return new Response(
        new ReadableStream({
            start(controller) {
                for (const event of events) {
                    controller.enqueue(
                        new TextEncoder().encode(`data: ${JSON.stringify(event)}\n\n`),
                    );
                }
                if (!open) controller.close();
            },
        }),
        { headers: { "Content-Type": "text/event-stream" } },
    );
}

/** The opening of a run on turn `turn`: its start, and the stage snapshot AgentCore sends first. */
export function runStart(turn = 0): AgUiEvent[] {
    return [
        { type: "RUN_STARTED", threadId: "thread-1", runId: `run-${turn}` },
        { type: "STATE_SNAPSHOT", snapshot: { stage: "", phase: "before" } },
    ];
}

/** The close of a run on turn `turn`. */
export function runEnd(turn = 0): AgUiEvent[] {
    return [
        { type: "STATE_SNAPSHOT", snapshot: { stage: "", phase: "after", isTerminal: false } },
        { type: "RUN_FINISHED", threadId: "thread-1", runId: `run-${turn}` },
    ];
}

/** One block of words, under AgentCore's `turn-{k}.{n}` id. */
export function words(text: string, turn = 0, block = 0): AgUiEvent[] {
    const messageId = `turn-${turn}.${block}`;
    return [
        { type: "TEXT_MESSAGE_START", messageId, role: "assistant" },
        { type: "TEXT_MESSAGE_CONTENT", messageId, delta: text },
        { type: "TEXT_MESSAGE_END", messageId },
    ];
}

/** A whole run that answers with words alone. */
export function textRun(text: string, turn = 0): AgUiEvent[] {
    return [...runStart(turn), ...words(text, turn), ...runEnd(turn)];
}

/** One run body the browser sent, as far as a test reads it. */
export type SentRun = {
    readonly threadId: string;
    readonly messages: readonly { id: string; role: string; content: unknown }[];
    readonly resume?: readonly { interruptId: string; status: string; payload?: unknown }[];
    readonly forwardedProps?: Record<string, unknown>;
};

/** The words of the newest user message in a run body. */
export function userWords(run: SentRun): string {
    const user = [...run.messages].reverse().find((message) => message.role === "user");
    if (!user) return "";
    if (typeof user.content === "string") return user.content;
    return (user.content as { type: string; text?: string }[])
        .filter((part) => part.type === "text")
        .map((part) => part.text ?? "")
        .join("");
}

/**
 * Answers each run with the next scripted reply and keeps what each run sent.
 *
 * @param replies One reply per run, in order.
 */
export function scriptedAgUi(replies: readonly Response[]) {
    const sent: SentRun[] = [];
    const queue = [...replies];

    const fetch: FetchLike = async (_url, init) => {
        sent.push(JSON.parse(String(init?.body ?? "{}")) as SentRun);
        const next = queue.shift();
        if (!next) throw new Error("the thread sent more runs than the script holds.");
        return next;
    };

    return { fetch, sent };
}

/** The one thread a harness runs on, under the id the host would have minted. */
const OneThread = {
    threadId: "thread-1",
    threads: [{ status: "regular" as const, id: "thread-1", remoteId: "thread-1" }],
};

/** The AG-UI runtime over a scripted fetch, for a test harness, on one thread named `thread-1`. */
export function useScriptedAgUiRuntime(fetch: FetchLike, attachments?: AttachmentAdapter) {
    const agent = useMemo(
        () => new HttpAgent({ url: "/v1/chat/agui", fetch: (url, init) => fetch(url, init) }),
        [fetch],
    );

    return useAgUiRuntime({
        agent,
        adapters: { threadList: OneThread, ...(attachments ? { attachments } : {}) },
    });
}
