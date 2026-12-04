<!-- License: MIT -->
<!-- The bar on top of the Traces page: the date range (a preset, or two days picked), the kind (job runs, API calls or
both), then the filters. Each list comes from the loaded runs and calls (duck.js `options`), so a new job or API method
shows up with no change to the page. -->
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
		<TabButtons :model-value="filters.kind" :options="kinds" data-kind @update:model-value="(kind) => set({ kind })" />
		<MultiSelect
			class="w-52"
			:model-value="filters.operations"
			:options="asOptions(options.operations)"
			:placeholder="__('Operation: all ({0})', [options.operations.length])"
			@update:model-value="(operations) => set({ operations })"
		/>
		<label for="hub-traces-result" class="sr-only">{{ __("Result") }}</label>
		<Select id="hub-traces-result" class="w-36" :model-value="filters.result" :options="results" @update:model-value="(result) => set({ result })" />
		<MultiSelect
			class="w-44"
			:model-value="filters.errorTypes"
			:options="asOptions(options.errorTypes)"
			:placeholder="__('Error type: any')"
			@update:model-value="(errorTypes) => set({ errorTypes })"
		/>
		<label for="hub-traces-started-by" class="sr-only">{{ __("Started by") }}</label>
		<Select id="hub-traces-started-by" class="w-40" :model-value="filters.startedBy" :options="startedBy" @update:model-value="(value) => set({ startedBy: value })" />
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
import { CALL, JOB } from "../lib/duck.js";
import { startedByChoices } from "../lib/runs.js";

const props = defineProps({
	// `{ preset, from, to }` (lib/range.js).
	range: { type: Object, required: true },
	// `{ kind, operations, result, errorTypes, startedBy, services }`.
	filters: { type: Object, required: true },
	// `{ operations, errorTypes, services }`: the values the loaded runs and calls have.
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
const kinds = [
	{ value: "all", label: __("All") },
	{ value: JOB, label: __("Jobs") },
	{ value: CALL, label: __("API calls") },
];
const results = [
	{ value: "all", label: __("Result: all") },
	{ value: "ok", label: __("Result: OK") },
	{ value: "failed", label: __("Result: failed") },
];
const startedBy = startedByChoices();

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
