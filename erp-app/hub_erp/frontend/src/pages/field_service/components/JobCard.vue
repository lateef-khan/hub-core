<!-- License: MIT -->
<!-- One job of the list, a link to the job. A job with no customer (finished, cancelled or taken away) shows its title. A contractor
user's card names its company when the person works for more than one. -->
<template>
	<RouterLink :to="{ name: 'job', params: { job: job.name } }" class="block rounded-lg border border-outline-gray-2 bg-surface-base p-3 hover:bg-surface-gray-1">
		<div class="flex items-start justify-between gap-2">
			<span class="text-base font-semibold text-ink-gray-9">
				{{ timeWindow(job.exp_start_date, job.exp_end_date, { withDay: tab !== "today" }) || __("No time planned") }}
			</span>
			<Badge :theme="isDone ? doneTheme(job) : job.status === 'Working' ? 'blue' : 'gray'" :label="__(isDone ? doneLabel(job) : job.status)" />
		</div>
		<p class="mt-1 text-sm font-medium text-ink-gray-8">{{ job.customer_name || job.subject }}</p>
		<p v-if="showCompany && job.company" class="text-sm text-ink-gray-6" data-company>{{ job.company }}</p>
		<p v-if="job.address" class="text-sm text-ink-gray-6">{{ job.address }}</p>
		<p v-if="job.serial_no" class="mt-1 text-sm text-ink-gray-6">{{ job.item_name || job.item_code }} · {{ job.serial_no }}</p>
		<p v-if="isDone && job.company" class="mt-1 text-xs text-ink-gray-5" data-finished>
			{{ job.name }}<template v-if="job.completed_on"> · {{ dayLabel(job.completed_on) }}</template>
		</p>
		<CoverageChips class="mt-2" :visit="job" />
	</RouterLink>
</template>

<script setup>
import { Badge } from "frappe-ui";
import { computed } from "vue";
import { RouterLink } from "vue-router";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { DONE } from "../lib/tabs.js";
import { dayLabel, doneLabel, doneTheme, timeWindow } from "../lib/visit.js";
import CoverageChips from "./CoverageChips.vue";

const props = defineProps({
	job: { type: Object, required: true },
	tab: { type: String, required: true },
});
const host = useHost();

const isDone = computed(() => props.tab === DONE);
const showCompany = (host.boot?.companies?.length ?? 0) > 1;
</script>
