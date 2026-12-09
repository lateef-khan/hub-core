// License: MIT
import { AbstractAgent, EventType } from "@ag-ui/client";
import { Observable } from "rxjs";

export class OfflineAgent extends AbstractAgent {
	constructor(name, reply) {
		super({ agentId: name, description: "Not connected yet" });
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

	clone() {
		const copy = super.clone();
		copy.reply = this.reply;
		return copy;
	}
}
