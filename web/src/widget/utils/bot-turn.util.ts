import type { BaseEvent } from "@ag-ui/client";
import type { ThreadAssistantMessagePart } from "@assistant-ui/react";

import type { BotTurn } from "../types/bot-turn.type";
import type { BotTool } from "../types/bot-tool.type";
import type { BotSource } from "../types/bot-source.type";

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
