import { EventType, HttpAgent } from "@ag-ui/client";
import { catchError, concatMap, from, of } from "rxjs";

import { call, serverReason } from "../../../../hub_erp/public/js/data/call.js";
import { __ } from "../../shared/i18n.js";

export const ROUTE = "/api/method/hub_erp.ask_ai.api.run";
export const OLD_CHAT = "hub_erp.ask_ai.api.chat";

export class AskAiAgent extends HttpAgent {
	constructor(name, csrfToken) {
		super({ agentId: name, url: `${ROUTE}?agent=${encodeURIComponent(name)}`, headers: { "X-Frappe-CSRF-Token": csrfToken } });
	}

	run(input) {
		let runId = null;
		const open = new Set();

		return super.run(input).pipe(
			concatMap((event) => {
				if (event.type === EventType.RUN_STARTED) runId = event.runId;
				if (event.type === EventType.TEXT_MESSAGE_START) open.add(event.messageId);
				if (event.type === EventType.TEXT_MESSAGE_END) open.delete(event.messageId);

				return event.type === EventType.RUN_ERROR ? answer(input, runId, open, event.message || stoppedMessage()) : of(event);
			}),
			catchError((error) => answer(input, runId, open, refusalOf(error))),
		);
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

function refusalOf(error) {
	try {
		const messages = JSON.parse(error?.payload?._server_messages ?? "[]").map((message) => JSON.parse(message).message);

		if (messages.length) return messages.join(" ");
	} catch {
	}

	return stoppedMessage();
}
