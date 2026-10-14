import type { ChatwootMessage } from "./wire.ts";

/** Must match the phone stamp in `ChatwootChannel.cs`. */
export const PhoneChannel = "phone";

/**
 * The widget never shows a phone line: the call is on its own record for staff, and the caller is not proven to be
 * the visitor, since a call lands on a thread by a number the visitor typed.
 */
export function saidOnThePhone(message: ChatwootMessage): boolean {
  return message.content_attributes?.channel === PhoneChannel;
}
