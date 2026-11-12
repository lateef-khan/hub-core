<!-- License: MIT -->
<!-- Who the customer is, and how to reach them: Call, Email and Open chat when there is something to open, Register a serial (the Register dialog, which the host opens; `registered` says
it saved, so the summary is read again) and New case. -->
<template>
	<section class="flex flex-wrap items-center gap-4 rounded-xl border border-outline-gray-2 bg-surface-base p-4">
		<Avatar :label="name" size="3xl" theme="blue" />
		<div class="min-w-60 flex-1">
			<span class="text-xl font-semibold text-ink-gray-9">{{ name }}</span>
			<div class="mt-1 flex flex-wrap gap-x-3 text-sm text-ink-gray-6">
				<span v-for="line in lines" :key="line">{{ line }}</span>
				<span v-if="!lines.length">{{ __("No phone, email or address on the customer.") }}</span>
			</div>
		</div>
		<div class="flex flex-wrap gap-2">
			<Button v-if="call" variant="outline" size="md" :label="__('Call')" @click="host.go(call)" />
			<Button v-if="email" variant="outline" size="md" :label="__('Email')" @click="host.go(email)" />
			<Button v-if="chat" variant="outline" size="md" :label="__('Open chat')" :href="chat" />
			<Button variant="outline" size="md" :label="__('Register a serial')" @click="host.registerSerial(data.customer.name, () => emit('registered'))" />
			<Button variant="solid" size="md" :label="__('New case')" @click="host.newCase(data.customer.name)" />
		</div>
	</section>
</template>

<script setup>
import { Avatar, Button } from "frappe-ui";
import { computed } from "vue";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { chatLink, mailLink, telLink } from "../lib/links.js";

const props = defineProps({ data: { type: Object, required: true } });
const emit = defineEmits(["registered"]);
const host = useHost();
const name = computed(() => props.data.customer.customer_name || props.data.customer.name);
const lines = computed(() => [props.data.customer.phone, props.data.customer.email, props.data.customer.address].filter(Boolean));
const call = computed(() => telLink(props.data.customer.phone));
const email = computed(() => mailLink(props.data.customer.email));
const chat = computed(() => chatLink(props.data.chat_url));
</script>
