import { HttpAgent } from "@ag-ui/client";

import type { FetchLike } from "@/shared/types/fetch-like.type";

import type { BotTurn } from "../types/bot-turn.type";
import { NoTurn } from "../bot-turn.constant";
import { foldEvent } from "../utils/bot-turn.util";

/**
 * One AI turn of the widget, over AgentCore's AG-UI endpoint.
 *
 * The widget's thread is a store it owns: Chatwoot rows, staff pushes and system notes beside the
 * AI's answer. So the widget does not hand its thread to an AG-UI runtime. An `@ag-ui/client` agent
 * runs the turn, and a subscriber watches its events and folds them into one answer the widget
 * puts in its own store (Adapter + Observer, decision D15 of AgentCore's AG-UI design,
 * `docs/superpowers/specs/2026-10-11-ag-ui-endpoint-design.md`).
 */

/** What one turn needs. */
type BotTurnRequest = {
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
