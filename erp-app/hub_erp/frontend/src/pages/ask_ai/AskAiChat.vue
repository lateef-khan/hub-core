<script setup>
import { CopilotChat, CopilotKitProvider } from "@copilotkit/vue/v2";
import { computed, ref } from "vue";

import { __ } from "../../shared/i18n.js";
import { AskAiAgent } from "./ask_ai_agent.js";
import { OfflineAgent } from "./offline_agent.js";
import OldChats from "./OldChats.vue";
import { PageContext } from "./page_context.js";

const props = defineProps({
	agents: { type: Array, required: true },
	connected: { type: Boolean, required: true },
	full: { type: Boolean, required: true },
	page: { type: String, default: "" },
});

const picked = ref(props.agents[0].name);
const thread = ref(undefined);
const fresh = ref(0);

const notConnected = __("Not connected yet. Nothing was sent: the assistant is not set up on this site.");
const chatAgents = Object.fromEntries(
	props.agents.map(({ name }) => [
		name,
		props.connected ? new AskAiAgent(name) : new OfflineAgent(name, notConnected),
	]),
);

const showOldChats = computed(() => props.full && props.connected);

const shared = {
	chatInputPlaceholder: __("Ask about this page..."),
	chatInputToolbarSendButtonLabel: __("Send"),
	assistantMessageToolbarCopyMessageLabel: __("Copy"),
	userMessageToolbarCopyMessageLabel: __("Copy"),
	chatScrollToBottomLabel: __("Scroll to bottom"),
};

const labels = props.connected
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

function startChat(name) {
	chatAgents[name].setMessages([]);
	picked.value = name;
	thread.value = undefined;
	fresh.value += 1;
}
</script>

<template>
	<CopilotKitProvider :self-managed-agents="chatAgents" :enable-inspector="false">
		<PageContext v-if="connected && page" :page="page" />
		<div class="hub-ask-ai-layout" :class="{ 'hub-ask-ai-layout-full': showOldChats }">
			<OldChats v-if="showOldChats" :agent="picked" :active="thread" @open="thread = $event" @start="startChat(picked)" />
			<div class="hub-ask-ai-conversation">
				<label v-if="agents.length > 1" class="hub-ask-ai-agent-picker">
					<span>{{ __("Agent") }}</span>
					<select :value="picked" @change="startChat($event.target.value)">
						<option v-for="agent in agents" :key="agent.name" :value="agent.name">{{ agent.title }}</option>
					</select>
				</label>
				<CopilotChat :key="`${picked}-${thread ?? fresh}`" :agent-id="picked" :thread-id="thread" :labels="labels" />
			</div>
		</div>
	</CopilotKitProvider>
</template>
