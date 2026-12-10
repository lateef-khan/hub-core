import { EventType, HttpAgent } from "@ag-ui/client";
import { catchError, concatMap, defer, from, of } from "rxjs";

import { call, serverReason } from "../../../../hub_erp/public/js/data/call.js";
import { __ } from "../../shared/i18n.js";

export const START = "hub_erp.ask_ai.api.start";
export const OLD_CHAT = "hub_erp.ask_ai.api.chat";

export class AskAiAgent extends HttpAgent {
	constructor(name) {
		super({ agentId: name, url: "" });
	}

	run(input) {
		let runId = null;
		const open = new Set();

		return defer(() => from(call(START, { agent: this.agentId, thread: input.threadId }, { silent: true }))).pipe(
			concatMap((started) => this.ask(input, started)),
			concatMap((event) => {
				if (event.type === EventType.RUN_STARTED) runId = event.runId;
				if (event.type === EventType.TEXT_MESSAGE_START) open.add(event.messageId);
				if (event.type === EventType.TEXT_MESSAGE_END) open.delete(event.messageId);

				return event.type === EventType.RUN_ERROR ? answer(input, runId, open, event.message || stoppedMessage()) : of(event);
			}),
			catchError((error) => answer(input, runId, open, serverReason(error) || stoppedMessage())),
		);
	}

	/**
	 * Post the run to Agno, at the address and with the run id and run note the start route gave, with no browser tool and
	 * no user of its own: Agno takes only the run the note names.
	 */
	ask(input, started) {
		const agno = new HttpAgent({ agentId: this.agentId, url: started.url, headers: { Authorization: `Bearer ${started.note}` } });
		agno.abortController = this.abortController;

		return agno.run({ ...input, runId: started.run_id, tools: [], forwardedProps: {} });
	}

	connect(input) {
		const started = { type: EventType.RUN_STARTED, threadId: input.threadId, runId: input.runId };
		const finished = { type: EventType.RUN_FINISHED, threadId: input.threadId, runId: input.runId };

		return from(call(OLD_CHAT, { agent: this.agentId, thread: input.threadId }, { silent: true, type: "GET" })).pipe(
			concatMap((messages) => from([started, { type: EventType.MESSAGES_SNAPSHOT, messages }, finished])),
			catchError((error) => answer(input, null, new Set(), serverReason(error) || stoppedMessage())),
		);
	}
}

function answer(input, runId, open, text) {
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
}

function stoppedMessage() {
	return __("The assistant could not answer. Try again in a minute.");
}
