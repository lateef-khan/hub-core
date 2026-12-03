<!-- License: MIT -->
<!-- The bar on top of the Job Events page: the date range (a preset, or two days picked), then the filters. Each list comes from
the loaded runs (duck.js `options`), so a new job shows up with no change to the page. -->
<template>
	<div class="flex flex-wrap items-center gap-2" data-filter-bar>
		<DateRangePicker
			class="w-60"
			:model-value="[range.from, range.to]"
			:clearable="false"
			:max="today"
			@update:model-value="pickDays"
		/>
		<TabButtons :model-value="range.preset || ''" :options="presets" @update:model-value="(preset) => emit('range', preset)" />
		<MultiSelect
			class="w-44"
			:model-value="filters.jobs"
			:options="asOptions(options.jobs)"
			:placeholder="__('Job: all ({0})', [options.jobs.length])"
			@update:model-value="(jobs) => set({ jobs })"
		/>
		<label for="hub-job-events-result" class="sr-only">{{ __("Result") }}</label>
		<Select id="hub-job-events-result" class="w-36" :model-value="filters.result" :options="results" @update:model-value="(result) => set({ result })" />
		<MultiSelect
			class="w-44"
			:model-value="filters.errorTypes"
			:options="asOptions(options.errorTypes)"
			:placeholder="__('Error type: any')"
			@update:model-value="(errorTypes) => set({ errorTypes })"
		/>
		<label for="hub-job-events-started-by" class="sr-only">{{ __("Started by") }}</label>
		<Select id="hub-job-events-started-by" class="w-40" :model-value="filters.startedBy" :options="startedBy" @update:model-value="(value) => set({ startedBy: value })" />
		<MultiSelect
			class="w-40"
			:model-value="filters.services"
			:options="asOptions(options.services)"
			:placeholder="__('Service: all')"
			@update:model-value="(services) => set({ services })"
		/>
	</div>
</template>

<script setup>
import { DateRangePicker, MultiSelect, Select, TabButtons } from "frappe-ui";

import { __ } from "../../../shared/i18n.js";

const props = defineProps({
	// `{ preset, from, to }` (lib/range.js).
	range: { type: Object, required: true },
	// `{ jobs, result, errorTypes, startedBy, services }`.
	filters: { type: Object, required: true },
	// `{ jobs, errorTypes, services }`: the values the loaded runs have.
	options: { type: Object, required: true },
	today: { type: String, required: true },
});
// `range` gets a preset's name, or `{ from, to }` for two picked days.
const emit = defineEmits(["range", "update:filters"]);

const presets = [
	{ value: "today", label: __("Today") },
	{ value: "7d", label: __("7 d") },
	{ value: "30d", label: __("30 d") },
	{ value: "90d", label: __("90 d") },
	{ value: "1y", label: __("1 y") },
];
const results = [
	{ value: "all", label: __("Result: all") },
	{ value: "ok", label: __("Result: OK") },
	{ value: "failed", label: __("Result: failed") },
];
const startedBy = [
	{ value: "all", label: __("Started by: any") },
	{ value: "scheduler", label: __("Started by: scheduler") },
	{ value: "enqueued", label: __("Started by: enqueued") },
];

function asOptions(values) {
	return values.map((value) => ({ value, label: value }));
}

function set(change) {
	emit("update:filters", { ...props.filters, ...change });
}

function pickDays(days) {
	const [from, to] = days || [];
	if (from && to) emit("range", { from, to });
}
</script>
