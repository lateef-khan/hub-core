<!-- License: MIT -->
<!-- The Tracking card of a Delivery Note: the carrier and the number, the status, the estimated delivery, the last update
     and every event, newest first. It asks the server when the form opens; Refresh asks again. Nothing is saved. -->
<template>
	<div class="flex flex-col gap-3 py-1 text-base text-ink-gray-8">
		<div class="flex flex-wrap items-center gap-x-3 gap-y-2">
			<span v-if="view?.carrierName" class="font-medium">{{ view.carrierName }}</span>
			<span class="break-all font-mono text-ink-gray-7">{{ trackingNumber }}</span>
			<Badge v-if="view" :theme="view.badge.theme" :label="view.badge.label" />
			<div class="ml-auto flex items-center gap-2">
				<a v-if="view?.link" class="text-ink-gray-8 underline" :href="view.link" target="_blank" rel="noopener noreferrer">{{ view.linkLabel }}</a>
				<Button :label="__('Refresh')" :loading="busy" @click="load(true)" />
			</div>
		</div>

		<Skeleton v-if="busy && !view" class="h-12 w-full rounded" aria-busy="true" />
		<p v-else-if="failed" class="text-ink-red-4">{{ __("The tracking status could not be read.") }}</p>

		<template v-if="view">
			<dl v-if="view.estimated || view.lastUpdate" class="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-4 gap-y-1">
				<template v-if="view.estimated">
					<dt class="text-ink-gray-6">{{ __("Estimated delivery") }}</dt>
					<dd>{{ view.estimated }}</dd>
				</template>
				<template v-if="view.lastUpdate">
					<dt class="text-ink-gray-6">{{ __("Last update") }}</dt>
					<dd>{{ [view.lastUpdate.when, view.lastUpdate.place, view.lastUpdate.description].filter(Boolean).join(" · ") }}</dd>
				</template>
			</dl>
			<p v-if="view.note" class="text-ink-gray-6">{{ view.note }}</p>
			<details v-if="view.events.length">
				<summary class="cursor-pointer text-ink-gray-7">{{ __("All events ({0})", [view.events.length]) }}</summary>
				<ol class="mt-2 flex flex-col gap-2 border-l border-outline-gray-2 pl-3">
					<li v-for="(event, index) in view.events" :key="index">
						<div>{{ event.description }}</div>
						<div class="text-sm text-ink-gray-6">{{ [event.when, event.place].filter(Boolean).join(" · ") }}</div>
					</li>
				</ol>
			</details>
		</template>
	</div>
</template>

<script setup>
import { Badge, Button, Skeleton } from "frappe-ui";
import { computed, onMounted, ref } from "vue";

import { useHost } from "../../shared/host.js";
import { __ } from "../../shared/i18n.js";
import { trackingView } from "./lib/view.js";

const props = defineProps({
	trackingNumber: { type: String, required: true },
	// A carrier or the note's Transporter; blank, the server finds it.
	carrier: { type: String, default: "" },
});
const host = useHost();
const answer = ref(null);
const busy = ref(false);
const failed = ref(false);
const view = computed(() => answer.value && trackingView(answer.value, __, host.formatDate, host.formatDateTime));
// `latest` drops the answer of an earlier press when a later one was made.
let latest = 0;

async function load(fresh = false) {
	const mine = ++latest;
	busy.value = true;
	failed.value = false;
	try {
		const args = { tracking_number: props.trackingNumber, ...(props.carrier ? { carrier: props.carrier } : {}), ...(fresh ? { fresh: 1 } : {}) };
		const found = await host.call(args);
		if (mine === latest) answer.value = found;
	} catch {
		if (mine === latest) failed.value = true;
	} finally {
		if (mine === latest) busy.value = false;
	}
}

onMounted(() => load());
</script>
