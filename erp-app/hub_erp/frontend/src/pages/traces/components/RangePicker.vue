<!-- License: MIT -->
<!-- The date range the page loads (lib/range.js): a preset, or two days picked. Days are UTC days, as the day files are. -->
<template>
	<div class="flex flex-wrap items-center gap-2" data-range>
		<DateRangePicker class="w-60" :model-value="[range.from, range.to]" :clearable="false" :max="today" @update:model-value="pickDays" />
		<TabButtons :model-value="range.preset || ''" :options="presets" @update:model-value="(preset) => emit('range', preset)" />
	</div>
</template>

<script setup>
import { DateRangePicker, TabButtons } from "frappe-ui";

import { __ } from "../../../shared/i18n.js";

defineProps({
	// `{ preset, from, to }` (lib/range.js).
	range: { type: Object, required: true },
	today: { type: String, required: true },
});
// `range` gets a preset's name, or `{ from, to }` for two picked days.
const emit = defineEmits(["range"]);

const presets = [
	{ value: "today", label: __("Today") },
	{ value: "7d", label: __("7 d") },
	{ value: "30d", label: __("30 d") },
	{ value: "90d", label: __("90 d") },
	{ value: "1y", label: __("1 y") },
];

function pickDays(days) {
	const [from, to] = days || [];
	if (from && to) emit("range", { from, to });
}
</script>
