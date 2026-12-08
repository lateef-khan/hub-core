<script setup>
// CopilotKit's own chat (`CopilotChat`, from @copilotkit/vue's v2 entry). The panel around it (the title, the page it is about, the
// history and close buttons) is the Desk script's (public/js/ask_ai.js).
//
// On a connected site (`hub_ask_ai_connected` in the boot, hub_erp/ask_ai/api.py) the chat talks to the site's agent in Agno
// through the site's Ask AI route (ask_ai_agent.js). On any other site it is the offline agent, which says "Not connected yet" and
// sends nothing.
import { CopilotChat, CopilotKitProvider } from "@copilotkit/vue/v2";

import { __ } from "../../shared/i18n.js";
import { AskAiAgent } from "./ask_ai_agent.js";
import { OfflineAgent } from "./offline_agent.js";

const connected = Boolean(window.frappe?.boot?.hub_ask_ai_connected);

const agent = connected
	? new AskAiAgent(window.frappe?.csrf_token ?? "")
	: new OfflineAgent(__("Not connected yet. Nothing was sent: the assistant is not set up on this site."));

const agents = { default: agent };

const shared = {
	chatInputPlaceholder: __("Ask about this page..."),
	chatInputToolbarSendButtonLabel: __("Send"),
	assistantMessageToolbarCopyMessageLabel: __("Copy"),
	userMessageToolbarCopyMessageLabel: __("Copy"),
	chatScrollToBottomLabel: __("Scroll to bottom"),
};

const labels = connected
	? {
			...shared,
			welcomeMessageText: __("Ask the assistant"),
			chatDisclaimerText: __("The assistant can read only what you may read. Check its answers."),
		}
	: {
			...shared,
			welcomeMessageText: __("Not connected yet"),
			chatDisclaimerText: __("The assistant is not set up yet. What you type stays in this browser tab."),
		};
</script>

<template>
	<!-- The inspector is CopilotKit's developer tool, and the only part of it in the browser that sends usage data: it is off. -->
	<CopilotKitProvider :self-managed-agents="agents" :enable-inspector="false">
		<CopilotChat :labels="labels" />
	</CopilotKitProvider>
</template>
