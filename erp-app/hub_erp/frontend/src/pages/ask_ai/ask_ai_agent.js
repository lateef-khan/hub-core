import { EventType, HttpAgent } from "@ag-ui/client";
import { catchError, concatMap, from, of } from "rxjs";

import { __ } from "../../shared/i18n.js";

export const ROUTE = "/api/method/hub_erp.ask_ai.api.run";

export class AskAiAgent extends HttpAgent {
	constructor(csrfToken) {
		// data-call-ok: the answer is an AG-UI stream, which hub_erp.data cannot read. The Desk session and its CSRF token sign the call in.
		super({ agentId: "default", url: ROUTE, headers: { "X-Frappe-CSRF-Token": csrfToken } });
	}

	run(input) {
		let runId = null;
		const open = new Set();

		const end = (text) => {
			const messageId = `ask-ai-stopped-${input.runId}`;
			const start = runId ? [] : [{ type: EventType.RUN_STARTED, threadId: input.threadId, runId: input.runId }];

			return from([
				...start,
				...[...open].map((id) => ({ type: EventType.TEXT_MESSAGE_END, messageId: id })),
				{ type: EventType.TEXT_MESSAGE_START, messageId, role: "assistant" },
				{ type: EventType.TEXT_MESSAGE_CONTENT, messageId, delta: text },
				{ type: EventType.TEXT_MESSAGE_END, messageId },
				{ type: EventType.RUN_FINISHED, threadId: input.threadId, runId: runId ?? input.runId },
			]);
		};

		return super.run(input).pipe(
			concatMap((event) => {
				if (event.type === EventType.RUN_STARTED) runId = event.runId;
				if (event.type === EventType.TEXT_MESSAGE_START) open.add(event.messageId);
				if (event.type === EventType.TEXT_MESSAGE_END) open.delete(event.messageId);

				return event.type === EventType.RUN_ERROR ? end(event.message || stoppedMessage()) : of(event);
			}),
			catchError((error) => end(refusalOf(error))),
		);
	}
}

function stoppedMessage() {
	return __("The assistant could not answer. Try again in a minute.");
}

function refusalOf(error) {
	try {
		const messages = JSON.parse(error?.payload?._server_messages ?? "[]").map((message) => JSON.parse(message).message);

		if (messages.length) return messages.join(" ");
	} catch {
	}

	return stoppedMessage();
}
