import type { CompleteAttachment, ThreadMessage } from "@assistant-ui/react";

/** One message as plain words: who said it, and what. */
export type Words = { readonly role: string; readonly content: string };

/**
 * What one attachment contributes to the words: a text file's text, which arrives already wrapped
 * in a tag naming it, or the name of anything else, such as a picture.
 */
function attachmentText(attachment: CompleteAttachment): string {
  const text = attachment.content
    .filter((part): part is { type: "text"; text: string } => part.type === "text")
    .map((part) => part.text)
    .join("");

  return text.length > 0 ? text : `[attachment: ${attachment.name}]`;
}

/**
 * Flattens one assistant-ui message into plain words, for a caller that sends text only: the
 * thread title, and the widget's line in Chatwoot.
 *
 * Attachments hang off the message rather than sitting in its content, so they are read separately
 * and placed ahead of the typed words: the reader should meet the material before the question
 * asked about it. Blocks are joined by a newline, while the content parts, pieces of one sentence,
 * are joined by nothing.
 */
export function wordsOf(
  message: Pick<ThreadMessage, "role" | "content"> & {
    attachments?: readonly CompleteAttachment[];
  },
): Words {
  const text = message.content
    .filter((part): part is { type: "text"; text: string } => part.type === "text")
    .map((part) => part.text)
    .join("");

  const attached = message.role === "user" ? (message.attachments ?? []).map(attachmentText) : [];

  return {
    role: message.role,
    content: [...attached, ...(text.length > 0 ? [text] : [])].join("\n"),
  };
}
