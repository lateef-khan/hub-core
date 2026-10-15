"use client";

import { useAssistantDataUI, type DataMessagePartProps } from "@assistant-ui/react";

import { File } from "@/components/assistant-ui/file";
import { fileHref } from "@/shared/utils/file-refs.util";

/**
 * AgentCore's own parts of a reply, as `@assistant-ui/react-ag-ui` hands them over.
 *
 * AgentCore sends what AG-UI has no event for as `CUSTOM` events, and the runtime keeps each as a
 * `data` part named after the event: a source it cited (`agentcore_source`), a file the agent
 * published (`agentcore_file`), and the ids its commit wrote (`agentcore_message_committed`, which
 * draws nothing).
 */

/** One cited source, as AgentCore spells it. */
export type AgentCoreSource = {
  readonly id: string;
  readonly call_id?: string;
  readonly source_type: "document" | "url";
  readonly title: string;
  readonly locator?: string;
  readonly url?: string | null;
  readonly media_type?: string;
  readonly origin?: string;
};

/** One file the agent published and the store kept, as AgentCore spells it. */
export type AgentCoreFile = {
  readonly name: string;
  readonly title?: string | null;
  readonly media_type: string;
  readonly length: number;
  readonly ref?: string | null;
};

/** The `data` part names AgentCore's events arrive under. */
export const SourcePart = "agentcore_source";
export const FilePart = "agentcore_file";

/** Whether a kept file is a picture the reply's words draw themselves, rather than a download. */
export function isPicture(mediaType: string): boolean {
  return mediaType.startsWith("image/") && !mediaType.includes("svg");
}

/**
 * One published file. A picture draws nothing here: the reply's words (or its OpenUI card) draw it
 * where the model put it. Anything else is a download row, pointing at the file by reference.
 */
function PublishedFile({ data }: DataMessagePartProps<AgentCoreFile>) {
  if (isPicture(data.media_type)) return null;

  return (
    <div data-slot="aui_assistant-message-file" className="py-1">
      <File
        type="file"
        status={{ type: "complete" }}
        data={fileHref(data.name)}
        mimeType={data.media_type}
        filename={data.title || data.name}
        sourceType="url"
      />
    </div>
  );
}

/**
 * Registers the renderer above for as long as it stays mounted. Mount once per thread — see
 * {@link ../thread.tsx}.
 */
export function AgentCoreFileUI() {
  useAssistantDataUI({ name: FilePart, render: PublishedFile });
  return null;
}
