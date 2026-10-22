import type {
  PartProviderMetadata,
  PartState,
  SourceMessagePart,
  ThreadMessage,
} from "@assistant-ui/react";

import {
  SourcePart,
  type AgentCoreSource,
} from "@/components/assistant-ui/elements/agentcore-parts";
import type { Source } from "@/components/assistant-ui/elements/sources";

/** One part of a reply, as the open message holds it or as the thread's list of messages holds it. */
type ReplyPart = PartState | ThreadMessage["content"][number];

/**
 * One provider-metadata bag, read defensively: the shape is ours by convention, not by type.
 */
function metadataString(bag: PartProviderMetadata[string] | undefined, key: string): string {
  const value = bag?.[key];
  return typeof value === "string" ? value : "";
}

/**
 * Turns one cited part into the card `Sources` draws. A `url` source gets its hostname, the
 * closest thing a card grid built for web citations has to a "domain". A `document` source has no
 * URL at all — a knowledge card's locator (`p.27`) says more than its media type ever could, so
 * that leads, and the producer name (`knowledge`) is the fallback when a card has no locator.
 */
function sourceCardOf(part: SourceMessagePart): Source {
  if (part.sourceType === "url") {
    // `title` is optional on the `url` variant of the wire type even though this app's own
    // producer always sets it (see `foldSource`'s `title ?? id` fallback) — fall back the same
    // way here so the type matches what is already true at runtime.
    return { id: part.id, domain: new URL(part.url).hostname, title: part.title ?? part.id };
  }

  const agentcore = part.providerMetadata?.agentcore;
  const locator = metadataString(agentcore, "locator");
  const origin = metadataString(agentcore, "origin");

  return { id: part.id, domain: locator || origin, title: part.title };
}

/** Turns one source AgentCore cited over AG-UI into the card `Sources` draws. */
function agentCoreSourceCardOf(source: AgentCoreSource): Source {
  if (source.source_type === "url" && source.url) {
    return {
      id: source.id,
      domain: new URL(source.url).hostname,
      title: source.title || source.id,
    };
  }

  return { id: source.id, domain: source.locator || source.origin || "", title: source.title };
}

/**
 * The cards a reply's parts cite, in the order the parts hold them.
 *
 * @param parts The parts of one message.
 * @returns A card for each source part, and none for any other part.
 */
export function sourceCardsOf(parts: readonly ReplyPart[]): Source[] {
  return parts.flatMap((part): Source[] => {
    if (part.type === "source") return [sourceCardOf(part)];
    if (part.type === "data" && part.name === SourcePart) {
      return [agentCoreSourceCardOf(part.data as AgentCoreSource)];
    }
    return [];
  });
}
