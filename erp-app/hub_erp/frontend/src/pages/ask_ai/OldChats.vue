<script setup>
import { ref, watch } from "vue";

import { read, serverReason } from "../../../../hub_erp/public/js/data/index.js";
import { __ } from "../../shared/i18n.js";

const OLD_CHATS = "hub_erp.ask_ai.api.chats";

const props = defineProps({
	agent: { type: String, required: true },
	active: { type: String, default: undefined },
});

const emit = defineEmits(["open", "start"]);

const chats = ref([]);
const failure = ref("");

watch(() => props.agent, load, { immediate: true });

async function load() {
	const agent = props.agent;
	try {
		const answer = await read("hub:ask-ai", OLD_CHATS, { agent }, { silent: true, type: "GET" });
		if (agent !== props.agent) return;
		chats.value = answer;
		failure.value = "";
	} catch (error) {
		if (agent !== props.agent) return;
		chats.value = [];
		failure.value = serverReason(error) || __("Your old chats could not be loaded.");
	}
}

function start() {
	emit("start");
	load();
}
</script>

<template>
	<nav class="hub-ask-ai-old-chats" :aria-label="__('Old chats')">
		<button type="button" class="hub-ask-ai-new-chat" @click="start">{{ __("New chat") }}</button>
		<p v-if="failure" class="hub-ask-ai-old-chats-note">{{ failure }}</p>
		<p v-else-if="!chats.length" class="hub-ask-ai-old-chats-note">{{ __("No old chats yet") }}</p>
		<ul v-else>
			<li v-for="chat in chats" :key="chat.id">
				<button type="button" :aria-current="chat.id === active ? 'true' : undefined" @click="emit('open', chat.id)">
					{{ chat.title || __("Untitled chat") }}
				</button>
			</li>
		</ul>
	</nav>
</template>
