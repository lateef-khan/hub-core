/** One message as the route spells it. */
export type WireTurnMessage = {
  readonly id: string;
  readonly role: "user" | "assistant";
  readonly content: readonly Record<string, unknown>[];
  readonly attachments?: readonly Record<string, unknown>[];
  readonly status?: Record<string, unknown>;
  readonly metadata?: { readonly custom?: Record<string, unknown> };
};
