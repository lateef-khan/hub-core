import { useAuiState } from "@assistant-ui/react";
import { useMemo } from "react";

import { FilePart, type AgentCoreFile } from "@/components/assistant-ui/elements/agentcore-parts";
import type { KeptFiles } from "@/shared/types/kept-files.type";

/** One message, as far as finding its files reads it. */
type Message = {
  readonly role: string;
  readonly content: readonly {
    readonly type: string;
    readonly name?: string;
    readonly data?: unknown;
    readonly filename?: string;
  }[];
};

/** The names of the files one message carries: a published file live, or a kept file on reload. */
function namesIn(message: Message): string[] {
  return message.content.flatMap((part) => {
    if (part.type === "data" && part.name === FilePart) return [(part.data as AgentCoreFile).name];
    if (part.type === "file" && typeof part.filename === "string") return [part.filename];
    return [];
  });
}

/**
 * The names of the files kept in the turn the current message belongs to, joined into one key so
 * the selector answers a string and a re-render with the same files is no state change.
 *
 * A turn is the assistant messages between one user message and the next. AgentCore names the files
 * a turn published once, at its end, and a turn with a tool call in the middle reaches the browser
 * as more than one message, so the words linking a file and the file itself may sit in different
 * messages of the same turn.
 */
function keptKey(messages: readonly Message[], index: number): string {
  let start = index;
  while (start > 0 && messages[start - 1]!.role !== "user") start -= 1;

  let end = index;
  while (end < messages.length - 1 && messages[end + 1]!.role !== "user") end += 1;

  return messages
    .slice(start, end + 1)
    .flatMap(namesIn)
    .join("\n");
}

/**
 * The files the host kept for the current message's turn, which are the only ones a `sandbox:`
 * link in its words can point at.
 */
export function useKeptFiles(): KeptFiles {
  const key = useAuiState((s) => keptKey(s.thread.messages as readonly Message[], s.message.index));

  return useMemo(() => new Set(key.length > 0 ? key.split("\n") : []), [key]);
}
