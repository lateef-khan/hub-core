<script setup>
// CopilotKit's own chat (`CopilotChat`, from @copilotkit/vue's v2 entry) with the offline agent. The panel around it (the
// title, the page it is about, the history and close buttons) is the Desk script's (public/js/ask_ai.js).
import { CopilotChat, CopilotKitProvider } from "@copilotkit/vue/v2";

import { __ } from "../../shared/i18n.js";
import { OfflineAgent } from "./offline_agent.js";

const agents = { default: new OfflineAgent(__("Not connected yet. Nothing was sent: the assistant is not set up on this site.")) };

const labels = {
	welcomeMessageText: __("Not connected yet"),
	chatInputPlaceholder: __("Ask about this page..."),
	chatDisclaimerText: __("The assistant is not set up yet. What you type stays in this browser tab."),
	chatInputToolbarSendButtonLabel: __("Send"),
	assistantMessageToolbarCopyMessageLabel: __("Copy"),
	userMessageToolbarCopyMessageLabel: __("Copy"),
	chatScrollToBottomLabel: __("Scroll to bottom"),
};
</script>

<template>
	<!-- The inspector is CopilotKit's developer tool, and the only part of it in the browser that sends usage data: it is off. -->
	<CopilotKitProvider :self-managed-agents="agents" :enable-inspector="false">
		<CopilotChat :labels="labels" />
	</CopilotKitProvider>
</template>
