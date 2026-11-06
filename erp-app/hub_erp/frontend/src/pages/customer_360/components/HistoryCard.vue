<!-- License: MIT -->
<!-- "History": what happened to the customer's units and cases, by day, newest first. -->
<template>
	<section class="flex min-w-0 flex-col gap-3 rounded-xl border border-outline-gray-2 bg-surface-base p-4">
		<h2 class="text-base font-medium text-ink-gray-9">{{ __("History") }}</h2>
		<p v-if="!days.length" class="text-sm text-ink-gray-5">{{ __("Nothing has happened yet.") }}</p>
		<div v-for="day in days" :key="day.day" :data-day="day.day">
			<h3 class="mb-1 text-sm text-ink-gray-5">{{ day.label }}</h3>
			<div v-for="event in day.events" :key="event.key" class="py-1">
				<div class="break-words">
					<a v-if="event.doctype && event.name" :href="host.formLink(event.doctype, event.name)">{{ event.kind }}</a>
					<span v-else>{{ event.kind }}</span>
					<span v-if="event.status" class="text-ink-gray-5"> · {{ __(event.status) }}</span>
				</div>
				<div v-if="event.detail || event.serial_no" class="break-words text-sm text-ink-gray-5">
					{{ [event.serial_no, event.detail].filter(Boolean).join(" · ") }}
				</div>
			</div>
		</div>
	</section>
</template>

<script setup>
import { computed } from "vue";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { dayGroups } from "../lib/timeline.js";

const props = defineProps({ data: { type: Object, required: true } });
const host = useHost();
const days = computed(() => dayGroups(props.data.history, host.today, __, host.formatDate));
</script>
