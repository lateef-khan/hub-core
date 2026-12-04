<!-- License: MIT -->
<!-- Saves what the Items card shows as a view (lib/views.js): a name, the operation and the field (read-only: they are what is on
screen), and a label and color for any value. A value with no label shows as it is. With a view open, it saves changes to it,
or saves a new one. -->
<template>
	<Dialog :open="true" :title="__('Save view')" size="xl" @update:open="(open) => !open && emit('close')">
		<div class="space-y-4" data-save-dialog>
			<FormControl v-model="name" :label="__('Name')" data-view-name />
			<dl class="grid grid-cols-[5rem_minmax(0,1fr)] gap-y-1.5 text-base">
				<dt class="text-ink-gray-5">{{ __("Operation") }}</dt>
				<dd class="break-all text-ink-gray-9">{{ operation }}</dd>
				<dt class="text-ink-gray-5">{{ __("Field") }}</dt>
				<dd class="break-all text-ink-gray-9">{{ fieldLabel(field) }}<span v-if="item" class="text-ink-gray-5"> · {{ __("of {0} items", [item]) }}</span></dd>
			</dl>

			<div>
				<p class="text-sm text-ink-gray-5">{{ __("Labels (optional; a value with no label shows as it is). The order here is the order in the chart.") }}</p>
				<ul class="mt-2 space-y-1.5" data-labels>
					<li v-for="row in rows" :key="row.value" class="grid grid-cols-[2rem_minmax(0,10rem)_minmax(0,1fr)] items-center gap-2">
						<input v-model="row.color" type="color" class="h-7 w-7 cursor-pointer rounded border border-outline-gray-2 bg-transparent" :aria-label="__('Color of {0}', [row.value])" />
						<span class="truncate text-base text-ink-gray-8" :title="row.value">{{ row.value }}</span>
						<TextInput v-model="row.label" :placeholder="row.value" :aria-label="__('Label of {0}', [row.value])" :data-label-for="row.value" />
					</li>
				</ul>
				<form class="mt-2 flex gap-2" @submit.prevent="addValue">
					<TextInput v-model="added" class="flex-1" :placeholder="__('A value not seen yet')" />
					<Button type="submit" icon-left="lucide-plus" :label="__('Add a value')" :disabled="!added.trim()" />
				</form>
			</div>

			<Alert v-if="error" theme="red" :title="error" />
			<Alert v-else-if="taken" theme="amber" :title="__('Replace the view {0}?', [taken.name])" />
		</div>

		<template #actions>
			<div class="flex flex-wrap items-center gap-2">
				<Badge theme="gray" :label="__('Saved in this browser')" />
				<span class="flex-1" />
				<Button :label="__('Cancel')" @click="emit('close')" />
				<template v-if="current">
					<Button :label="__('Save as new')" :disabled="!ready" @click="save(null)" />
					<Button variant="solid" :label="__('Save changes')" :disabled="!ready" @click="save(current.id)" />
				</template>
				<Button v-else variant="solid" :label="taken ? __('Replace') : __('Save')" :disabled="!ready" data-save @click="save(taken?.id ?? null)" />
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { Alert, Badge, Button, Dialog, FormControl, TextInput } from "frappe-ui";
import { computed, ref } from "vue";

import { __ } from "../../../shared/i18n.js";
import { NO_VALUE, OTHER, fieldLabel } from "../lib/breakdown.js";
import { chartColors } from "../lib/theme_colors.js";

const props = defineProps({
	operation: { type: String, required: true },
	item: { type: String, default: null },
	field: { type: String, required: true },
	// The legend's entries on screen (lib/breakdown.js), with their label and color.
	series: { type: Array, default: () => [] },
	// The view open, if any: its name and its values come first.
	current: { type: Object, default: null },
	// Every saved view, to warn of a name that is taken.
	views: { type: Array, default: () => [] },
	// Why the last save failed (the browser would not keep it), if it did.
	error: { type: String, default: "" },
});
// `save` gets `{ id, name, values }`: `id` null for a new view.
const emit = defineEmits(["save", "close"]);

// The picker's start for a value with no color on screen: the theme's "other" grey.
const blank = chartColors().other;
const name = ref(props.current?.name ?? "");
const added = ref("");

// The view's own values first, in its order, then the values on screen it has not got. Other and (no value) are not values.
const rows = ref(
	(() => {
		const seen = props.series.filter((entry) => entry.value !== OTHER && entry.value !== NO_VALUE);
		const sameField = props.current?.field === props.field && props.current?.item === props.item;
		const kept = sameField ? props.current.values : [];
		const color = (value) => seen.find((entry) => entry.value === value)?.color;
		return [
			...kept.map((entry) => ({ value: entry.value, label: entry.label, color: entry.color || color(entry.value) || blank, given: entry.color })),
			...seen.filter((entry) => !kept.some((other) => other.value === entry.value)).map((entry) => ({ value: entry.value, label: "", color: entry.color, given: null })),
		].map((row) => ({ ...row, start: row.color }));
	})()
);

const ready = computed(() => name.value.trim().length > 0);
const taken = computed(() => props.views.find((view) => view.name === name.value.trim() && view.id !== props.current?.id) ?? null);

function addValue() {
	const value = added.value.trim();
	if (value && !rows.value.some((row) => row.value === value)) rows.value.push({ value, label: "", color: blank, start: blank, given: null });
	added.value = "";
}

// A color is kept only when the user picked it (or the view had it): the others follow the chart's palette.
function save(id) {
	const values = rows.value.map((row) => ({ value: row.value, label: row.label.trim(), color: row.color !== row.start ? row.color : row.given }));
	emit("save", { id, name: name.value.trim(), values });
}
</script>
