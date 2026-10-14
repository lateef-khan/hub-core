import { HttpAgent, type BaseEvent } from "@ag-ui/client";
import type { ThreadAssistantMessagePart } from "@assistant-ui/react";

import type { FetchLike } from "@/lib/apiClient";

/**
 * One AI turn of the widget, over AgentCore's AG-UI endpoint.
 *
 * The widget's thread is a store it owns: Chatwoot rows, staff pushes and system notes beside the
 * AI's answer. So the widget does not hand its thread to an AG-UI runtime. An `@ag-ui/client` agent
 * runs the turn, and a subscriber watches its events and folds them into one answer the widget
 * puts in its own store (Adapter + Observer, decision D15 of AgentCore's AG-UI design,
 * `docs/superpowers/specs/2026-10-11-ag-ui-endpoint-design.md`).
 */

/** One run of words, or one tool call by its id, in the order the answer arrived. */
export type BotItem =
  | { readonly type: "text"; readonly messageId: string; readonly text: string }
  | { readonly type: "tool"; readonly callId: string };

/** One tool call, with what it answered once it has. */
export type BotTool = {
  readonly callId: string;
  readonly name: string;
  readonly argsText: string;
  readonly result?: unknown;
  readonly failed?: boolean;
};

/** One source the answer cited, as AgentCore spells it. */
export type BotSource = {
  readonly id: string;
  readonly call_id?: string;
  readonly source_type?: string;
  readonly title?: string;
  readonly locator?: string;
  readonly url?: string | null;
  readonly media_type?: string;
  readonly origin?: string;
};

/** The answer so far. */
export type BotTurn = {
  readonly items: readonly BotItem[];
  readonly tools: readonly BotTool[];
  readonly sources: readonly BotSource[];
  /** The stage the conversation is in, from the run's state snapshots. */
  readonly stage: string | null;
  /** Whether the stage the turn moved to ends the conversation. */
  readonly isTerminal: boolean;
  /** Why AgentCore refused or ended the run, when it did. */
  readonly error: { readonly code: string | null; readonly message: string } | null;
};

export const NoTurn: BotTurn = {
  items: [],
  tools: [],
  sources: [],
  stage: null,
  isTerminal: false,
  error: null,
};

/** AgentCore's name for a cited source's `CUSTOM` event. */
const SourceEvent = "agentcore_source";

/** Reads a tool's answer back into the shape it was given in, when it was JSON. */
function resultOf(content: string): unknown {
  try {
    return JSON.parse(content) as unknown;
  } catch {
    return content;
  }
}

/** Replaces the tool with this id. */
function withTool(turn: BotTurn, callId: string, next: (tool: BotTool) => BotTool): BotTurn {
  return { ...turn, tools: turn.tools.map((tool) => (tool.callId === callId ? next(tool) : tool)) };
}

/**
 * Folds one AG-UI event into the answer. Pure: the same events always fold to the same answer.
 *
 * @param turn The answer so far.
 * @param event One event of the run.
 * @returns The answer with the event in it.
 */
export function foldEvent(turn: BotTurn, event: BaseEvent): BotTurn {
  const e = event as BaseEvent & Record<string, unknown>;

  switch (event.type) {
    case "TEXT_MESSAGE_CONTENT": {
      const messageId = String(e.messageId ?? "");
      const delta = String(e.delta ?? "");
      const last = turn.items.at(-1);
      if (last?.type === "text" && last.messageId === messageId) {
        return {
          ...turn,
          items: [...turn.items.slice(0, -1), { ...last, text: last.text + delta }],
        };
      }
      return { ...turn, items: [...turn.items, { type: "text", messageId, text: delta }] };
    }
    case "TOOL_CALL_START": {
      const callId = String(e.toolCallId);
      if (turn.tools.some((tool) => tool.callId === callId)) return turn;
      return {
        ...turn,
        items: [...turn.items, { type: "tool", callId }],
        tools: [...turn.tools, { callId, name: String(e.toolCallName ?? ""), argsText: "" }],
      };
    }
    case "TOOL_CALL_ARGS":
      return withTool(turn, String(e.toolCallId), (tool) => ({
        ...tool,
        argsText: tool.argsText + String(e.delta ?? ""),
      }));
    case "TOOL_CALL_RESULT":
      return withTool(turn, String(e.toolCallId), (tool) => ({
        ...tool,
        result: resultOf(String(e.content ?? "")),
        failed: e.isError === true,
      }));
    case "CUSTOM":
      return e.name === SourceEvent && typeof e.value === "object" && e.value !== null
        ? { ...turn, sources: [...turn.sources, e.value as BotSource] }
        : turn;
    case "STATE_SNAPSHOT": {
      const snapshot = (e.snapshot ?? {}) as { stage?: unknown; isTerminal?: unknown };
      return {
        ...turn,
        stage: typeof snapshot.stage === "string" ? snapshot.stage : turn.stage,
        isTerminal: snapshot.isTerminal === true,
      };
    }
    case "RUN_ERROR":
      return {
        ...turn,
        error: {
          code: typeof e.code === "string" ? e.code : null,
          message: String(e.message ?? ""),
        },
      };
    default:
      return turn;
  }
}

/** A tool call's arguments, read back into an object; `{}` until they parse. */
function argsOf(argsText: string): Record<string, unknown> {
  try {
    const args = JSON.parse(argsText) as unknown;
    return typeof args === "object" && args !== null ? (args as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

/** One cited source as the part assistant-ui draws. A `url` source without its link degrades to a document. */
function sourceContent(source: BotSource): ThreadAssistantMessagePart {
  const shared = {
    type: "source" as const,
    id: source.id,
    title: source.title ?? source.id,
    ...(source.call_id ? { parentId: source.call_id } : {}),
    providerMetadata: { agentcore: { origin: source.origin ?? "", locator: source.locator ?? "" } },
  };

  return source.source_type === "url" && source.url
    ? { ...shared, sourceType: "url", url: source.url }
    : { ...shared, sourceType: "document", mediaType: source.media_type ?? "" };
}

/**
 * The answer as the parts assistant-ui draws: each run of words and each tool call in arrival
 * order, then the sources. One part per run of words, so a program after a sentence starts its own
 * part and draws.
 */
export function contentOf(turn: BotTurn): ThreadAssistantMessagePart[] {
  const tools = new Map(turn.tools.map((tool) => [tool.callId, tool]));

  return [
    ...turn.items.flatMap((item): ThreadAssistantMessagePart[] => {
      if (item.type === "text")
        return item.text.length > 0 ? [{ type: "text", text: item.text }] : [];
      const tool = tools.get(item.callId);
      if (!tool) return [];
      return [
        {
          type: "tool-call",
          toolCallId: tool.callId,
          toolName: tool.name,
          args: argsOf(tool.argsText),
          argsText: tool.argsText,
          ...(tool.result !== undefined
            ? { result: tool.result, isError: tool.failed === true }
            : {}),
        } as ThreadAssistantMessagePart,
      ];
    }),
    ...turn.sources.map(sourceContent),
  ];
}

/** AgentCore refused the turn, or a door in front of it did. */
export class BotTurnRefusedError extends Error {
  constructor(
    readonly status: number | null,
    message: string,
    readonly code: string | null = null,
  ) {
    super(message);
    this.name = "BotTurnRefusedError";
  }
}

/** What one turn needs. */
export type BotTurnRequest = {
  /** The public AG-UI route. */
  readonly url: string;
  /** AgentCore's id of the visitor's chat. */
  readonly threadId: string;
  /** What the visitor said. */
  readonly text: string;
  /** How the run reaches the host: the visitor's fetch, already shaping the run. */
  readonly fetch: FetchLike;
  readonly signal: AbortSignal;
  /** Called with the answer so far, after every event. */
  readonly onTurn: (turn: BotTurn) => void;
};

/**
 * Runs one turn and watches it.
 *
 * @returns The finished answer.
 * @throws {BotTurnRefusedError} When the host refused the turn: a door's HTTP status (such as 409
 *   when a person has the chat), or AgentCore's `RUN_ERROR` with its code.
 */
export async function runBotTurn(request: BotTurnRequest): Promise<BotTurn> {
  const agent = new HttpAgent({
    url: request.url,
    fetch: (url, init) => request.fetch(url, init),
  });
  agent.threadId = request.threadId;
  agent.messages = [{ id: crypto.randomUUID(), role: "user", content: request.text }];

  const abortController = new AbortController();
  const abort = () => abortController.abort();
  request.signal.addEventListener("abort", abort, { once: true });

  let turn = NoTurn;

  try {
    await agent.runAgent(
      { abortController },
      {
        onEvent: ({ event }) => {
          turn = foldEvent(turn, event);
          request.onTurn(turn);
        },
      },
    );
  } catch (error) {
    if (turn.error === null) {
      const status = (error as { status?: unknown }).status;
      throw typeof status === "number"
        ? new BotTurnRefusedError(status, error instanceof Error ? error.message : String(error))
        : error;
    }
  } finally {
    request.signal.removeEventListener("abort", abort);
  }

  if (request.signal.aborted) throw new DOMException("The turn was stopped.", "AbortError");
  if (turn.error !== null) throw new BotTurnRefusedError(null, turn.error.message, turn.error.code);

  return turn;
}
