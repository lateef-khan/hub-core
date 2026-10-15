import type { ChatwootMessage } from "../types/chatwoot-message.type.ts";
import { PhoneChannel } from "../channel.constant";

/**
 * The widget never shows a phone line: the call is on its own record for staff, and the caller is not proven to be
 * the visitor, since a call lands on a thread by a number the visitor typed.
 */
export function saidOnThePhone(message: ChatwootMessage): boolean {
  return message.content_attributes?.channel === PhoneChannel;
}
