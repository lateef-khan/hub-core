<!-- License: MIT -->
<!-- "My visits": the technician's open visits, today first. A tap opens the visit. -->
<template>
	<div class="space-y-4">
		<div v-if="loading" class="space-y-2" aria-busy="true">
			<Skeleton v-for="n in 3" :key="n" class="h-24 w-full rounded-lg" />
		</div>
		<Alert v-else-if="failed" theme="red" :title="__('The visits did not load.')" :primary-action="{ label: __('Try again'), onClick: load }" />
		<p v-else-if="!groups.length" class="rounded-lg border border-outline-gray-2 p-4 text-center text-sm text-ink-gray-6">
			{{ __("No visits are assigned to you.") }}
		</p>
		<section v-for="group in shown" :key="group.key" :data-group="group.key">
			<h2 class="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-gray-5">
				{{ group.label }} <span class="font-normal">({{ group.visits.length }})</span>
			</h2>
			<ul class="space-y-2">
				<li v-for="visit in group.visits" :key="visit.name">
					<a
						:href="visitUrl(visit.name)"
						class="block rounded-lg border border-outline-gray-2 bg-surface-white p-3 hover:bg-surface-gray-1"
						@click.prevent="host.open(visit.name)"
					>
						<div class="flex items-start justify-between gap-2">
							<span class="text-base font-semibold text-ink-gray-9">
								{{ timeWindow(visit.exp_start_date, visit.exp_end_date, { withDay: group.key !== "today" }) || __("No time planned") }}
							</span>
							<Badge :theme="visit.status === 'Working' ? 'blue' : 'gray'" :label="__(visit.status)" />
						</div>
						<p class="mt-1 text-sm font-medium text-ink-gray-8">{{ visit.customer_name }}</p>
						<p v-if="visit.address" class="text-sm text-ink-gray-6">{{ visit.address }}</p>
						<p v-if="visit.serial_no" class="mt-1 text-sm text-ink-gray-6">
							{{ visit.item_name || visit.item_code }} · {{ visit.serial_no }}
						</p>
						<CoverageChips class="mt-2" :visit="visit" />
					</a>
				</li>
			</ul>
		</section>
	</div>
</template>

<script setup>
import { Alert, Badge, Skeleton } from "frappe-ui";
import { computed, onMounted, ref } from "vue";

import { useHost } from "../../../shared/host.js";
import { __ } from "../../../shared/i18n.js";
import { timeWindow } from "../lib/visit.js";
import CoverageChips from "./CoverageChips.vue";

const host = useHost();
const groups = ref([]);
const loading = ref(true);
const shown = computed(() => (loading.value || failed.value ? [] : groups.value));
const failed = ref(false);

const visitUrl = (task) => `/desk/my-visits/${encodeURIComponent(task)}`;

async function load() {
	loading.value = true;
	failed.value = false;
	try {
		groups.value = (await host.call("my_visits")).groups;
	} catch {
		failed.value = true;
	} finally {
		loading.value = false;
	}
}

onMounted(load);
</script>
