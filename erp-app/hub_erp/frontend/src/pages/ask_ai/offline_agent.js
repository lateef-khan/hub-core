// License: MIT
// The agent the Ask AI chat talks to while no backend is connected (docs/erp-app/ask-ai/index.md). CopilotKit's provider will not start
// without a runtime address, a CopilotKit key or an agent, so the chat gets this one: it runs in the browser, sends nothing
// anywhere, and answers every message with `reply`. A real agent takes its place when a backend is connected.
import { AbstractAgent, EventType } from "@ag-ui/client";
import { Observable } from "rxjs";

export class OfflineAgent extends AbstractAgent {
	constructor(reply) {
		super({ agentId: "default", description: "Not connected yet" });
		this.reply = reply;
	}

	run({ threadId, runId }) {
		return new Observable((subscriber) => {
			const messageId = `offline-${runId}`;

			subscriber.next({ type: EventType.RUN_STARTED, threadId, runId });
			subscriber.next({ type: EventType.TEXT_MESSAGE_START, messageId, role: "assistant" });
			subscriber.next({ type: EventType.TEXT_MESSAGE_CONTENT, messageId, delta: this.reply });
			subscriber.next({ type: EventType.TEXT_MESSAGE_END, messageId });
			subscriber.next({ type: EventType.RUN_FINISHED, threadId, runId });
			subscriber.complete();
		});
	}

	// CopilotKit copies an agent for each chat thread; the copy answers the same way.
	clone() {
		const copy = super.clone();
		copy.reply = this.reply;
		return copy;
	}
}
