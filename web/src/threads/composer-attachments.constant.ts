import {
  SimpleImageAttachmentAdapter,
  type PendingAttachment,
  type CompleteAttachment,
  CompositeAttachmentAdapter,
  SimpleTextAttachmentAdapter,
} from "@assistant-ui/react";

/**
 * The image adapter, with the picked file's name on the picture it sends. assistant-ui's own
 * leaves the name off, so AgentCore would file the upload as "image" and the history route would
 * hand it back under that name.
 */
class NamedImageAttachmentAdapter extends SimpleImageAttachmentAdapter {
  override async send(attachment: PendingAttachment): Promise<CompleteAttachment> {
    const sent = await super.send(attachment);

    return {
      ...sent,
      content: sent.content.map((part) =>
        part.type === "image" ? { ...part, filename: attachment.name } : part,
      ),
    };
  }
}

/**
 * What the composer accepts when someone attaches a file.
 *
 * Without this the composer has no attachment support at all: assistant-ui reads the capability off
 * the presence of this adapter. Built once: both adapters are stateless. The image adapter is first
 * because the order decides which one claims a file, and the text adapter's list is the narrower.
 * A picture goes up as its bytes and AgentCore files it in the blob store; a text file goes up as
 * text, wrapped in a tag naming it.
 */
export const composerAttachments = new CompositeAttachmentAdapter([
  new NamedImageAttachmentAdapter(),
  new SimpleTextAttachmentAdapter(),
]);
