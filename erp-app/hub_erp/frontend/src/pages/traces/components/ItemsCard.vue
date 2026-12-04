<!-- License: MIT -->
<!-- The Items card, under the runs chart (docs/erp-app/traces-items.md): one operation's items a day (or a
week), stacked by the values of one field the user picks. The fields are the ones the loaded items have (duck.js
`itemFields`): Hub Core knows no operation's keys. The 8 values most items have get a color, then Other and (no value). A click on
a value in the legend keeps, in the run table, the runs with such an item; the chart's own legend hides a value. -->
<template>
	<section ref="card" class="rounded-lg border border-outline-gray-2 p-3" data-items-card>
		<div class="flex flex-wrap items-center gap-2">
			<h2 class="text-base font-medium text-ink-gray-9">{{ grain === "week" ? __("Items per week by") : __("Items per day by") }}</h2>
			<Combobox
				v-if="operation"
				class="w-72"
				:model-value="pickedKey"
				:options="fieldOptions"
				:placeholder="__('Pick a field')"
				:aria-label="__('Field')"
				data-field-picker
				@update:model-value="pickField"
			/>
			<span v-if="picked?.item" class="min-w-0 truncate text-sm text-ink-gray-5">{{ __("of {0} items", [splitName(picked.item).short]) }}</span>
			<span class="flex-1" />
			<template v-if="operation && shown?.total">
				<TabButtons v-model="scale" :options="scales" />
				<Button :label="__('Save view')" icon-left="lucide-bookmark" data-save-view @click="emit('save', shown.series)" />
			</template>
		</div>

		<div v-if="!operation" class="mt-3 text-sm text-ink-gray-6" data-pick-operation>
			<p>{{ __("Pick one operation to see its items by a field. These have items in the range:") }}</p>
			<div class="mt-2 flex flex-wrap gap-1.5">
				<Button v-for="name in operations" :key="name" size="sm" :label="splitName(name).short" :title="name" @click="emit('pick-operation', name)" />
			</div>
		</div>

		<p v-else-if="fields && !fields.kinds.length" class="mt-3 text-sm text-ink-gray-6" data-no-items>
			{{ __("This operation has no items in the range. How to record items: docs/erp-app/traces.md, \"Recording items\".") }}
		</p>

		<Alert v-else-if="missingField" class="mt-3" theme="amber" :title="__('The field {0} is not on these items in the range.', [picked.field])" data-missing-field>
			{{ __("The fields that are there: {0}. Pick another field, or widen the range.", [fieldNames || __("none")]) }}
		</Alert>

		<template v-else-if="shown">
			<p v-if="tooMany" class="mt-2 text-sm text-ink-amber-4" data-too-many>
				{{ __("This field has {0} values. The chart shows the {1} most common. The other {2} values ({3} items, {4}%) are in Other.", tooMany) }}
			</p>
			<div class="mt-2 h-72">
				<BarChart
					:data="shown.data"
					x="period"
					:y="shown.series.map((entry) => entry.key)"
					:stacked="scale === 'share' ? 'normalized' : true"
					:series-config="seriesConfig"
					:loading="busy && !shown.data.length"
					v-model:hidden-series="hidden"
				/>
			</div>
			<p class="mt-2 text-sm text-ink-gray-5">{{ __("Click a value to show only the runs with such items in the table below.") }}</p>
			<ul class="mt-1 max-w-2xl divide-y divide-outline-gray-1 text-base" data-legend>
				<li v-for="entry in shown.series" :key="entry.key">
					<button
						type="button"
						class="grid w-full grid-cols-[1rem_minmax(0,1fr)_auto_3.5rem] items-center gap-2 rounded px-1 py-1.5 text-left hover:bg-surface-gray-1"
						:class="[isMatched(entry) ? 'bg-surface-gray-2' : '', hidden.includes(entry.key) ? 'opacity-50' : '']"
						:aria-pressed="isMatched(entry)"
						:data-value="entry.value"
						@click="emit('filter', isMatched(entry) ? null : entry)"
					>
						<span class="size-2.5 rounded-full" :style="{ backgroundColor: entry.color }" />
						<span class="min-w-0">
							<span class="block truncate text-ink-gray-9">{{ entry.label }}</span>
							<span v-if="entry.label !== entry.value && !entry.value.startsWith(':') && picked.field !== RESULT" class="block truncate text-sm text-ink-gray-5">{{ entry.value }}</span>
						</span>
						<span class="text-right tabular-nums text-ink-gray-8">{{ count(entry.items) }}</span>
						<span class="text-right tabular-nums text-ink-gray-5">{{ percent(entry.share) }}</span>
					</button>
				</li>
				<li class="grid grid-cols-[1rem_minmax(0,1fr)_auto_3.5rem] gap-2 px-1 py-1.5 text-ink-gray-6">
					<span />
					<span>{{ __("All items · {0} a day", [perDay]) }}</span>
					<span class="text-right tabular-nums">{{ count(shown.total) }}</span>
					<span />
				</li>
			</ul>
		</template>
	</section>
</template>

<script setup>
import { BarChart, useChartTokens } from "frappe-ui/charts";
import { Alert, Button, Combobox, TabButtons } from "frappe-ui";
import { computed, ref, watch } from "vue";

import { __ } from "../../../shared/i18n.js";
import { COLORED, NAME, OTHER, RESULT, breakdown, fieldLabel } from "../lib/breakdown.js";
import { count, splitName, valueCount } from "../lib/format.js";
import { chartColors } from "../lib/theme_colors.js";

const props = defineProps({
	// The one operation (a job's or an API call's method) in the Operation filter that has items, or null.
	operation: { type: String, default: null },
	// The operations with items in the range, to pick from.
	operations: { type: Array, default: () => [] },
	// duck.js `itemFields`, for `operation`.
	fields: { type: Object, default: null },
	// `{ item, field }`: the field picked.
	picked: { type: Object, default: null },
	// duck.js `itemsPerPeriod`, for `picked`.
	counted: { type: Object, default: null },
	// The labels and colors of the view open (lib/views.js), if any.
	values: { type: Array, default: () => [] },
	// The value the run table is kept to (whereOf's `itemMatch`), if any.
	itemMatch: { type: Object, default: null },
	// "day" or "week", as the runs chart.
	grain: { type: String, default: "day" },
	// The number of days of the range, for the day average.
	days: { type: Number, default: 1 },
	busy: { type: Boolean, default: false },
});
// `filter` gets a legend entry (or null to show every run again); `save` gets the values on screen.
const emit = defineEmits(["pick-operation", "pick-field", "filter", "save"]);

const card = ref();
const { tokens } = useChartTokens(card);
const scale = ref("count");
const hidden = ref([]);
const scales = [
	{ value: "count", label: __("Count") },
	{ value: "share", label: __("Share %") },
];

const keyOf = (item, field) => JSON.stringify([item ?? null, field]);
const pickedKey = computed(() => (props.picked ? keyOf(props.picked.item, props.picked.field) : null));

const shown = computed(() =>
	props.counted && props.picked
		? breakdown(props.counted.rows, {
				field: props.picked.field,
				values: props.values,
				colors: tokens.value.categorical,
				// (no value) is the theme's "other" grey: it is not a value of its own.
				grey: chartColors(card.value).other,
			})
		: null
);
const seriesConfig = computed(() => Object.fromEntries((shown.value?.series ?? []).map((entry) => [entry.key, { label: entry.label, color: entry.color }])));

// A field of the attributes that the operation's items in the range do not have: a view of a key renamed since, say.
const missingField = computed(() => {
	const picked = props.picked;
	if (!picked || !props.fields || picked.field === RESULT || picked.field === NAME) return false;

	return !props.fields.fields.some((field) => field.field === picked.field && (field.item === picked.item || !picked.item));
});
const fieldNames = computed(() => [...new Set((props.fields?.fields ?? []).map((field) => field.field))].join(", "));

const tooMany = computed(() => {
	const values = props.counted?.values ?? 0;
	const other = shown.value?.series.find((entry) => entry.value === OTHER);
	if (values <= COLORED || !other) return null;

	return [count(values), COLORED, count(values - COLORED), count(other.items), Math.round(other.share * 100)];
});

const perDay = computed(() => {
	const value = (shown.value?.total ?? 0) / Math.max(props.days, 1);
	return value < 10 ? value.toFixed(1) : count(Math.round(value));
});

const fieldOptions = computed(() => {
	const fields = props.fields;
	if (!fields) return [];

	const always = [{ label: fieldLabel(RESULT), value: keyOf(null, RESULT), description: __("OK or Failed, from the item's status") }];
	if (fields.kinds.length > 1) {
		always.push({ label: fieldLabel(NAME), value: keyOf(null, NAME), description: valueCount(fields.kinds.length) });
	}
	const groups = fields.kinds.map((kind) => ({
		group: __("Fields of {0} items", [splitName(kind.item).short]),
		options: fields.fields
			.filter((field) => field.item === kind.item)
			.map((field) => ({ label: field.field, value: keyOf(kind.item, field.field), description: describe(field, kind.items) })),
	}));
	return [{ group: __("Always there"), options: always }, ...groups.filter((group) => group.options.length)];
});

// The legend's entries on screen, with their label and color, for the save dialog.
defineExpose({ series: computed(() => shown.value?.series ?? []) });

// A new field or operation shows every value again.
watch(pickedKey, () => {
	hidden.value = [];
});

function describe(field, items) {
	const parts = [valueCount(field.values), __("on {0}% of items", [Math.round((100 * field.items) / Math.max(items, 1))])];
	if (field.samples.length) parts.push(field.samples.join(", "));
	if (field.values > COLORED) parts.push(__("{0} shown, the rest in Other", [COLORED]));
	return parts.join(" · ");
}

function pickField(key) {
	if (!key) return;

	const [item, field] = JSON.parse(key);
	emit("pick-field", { item, field });
}

function isMatched(entry) {
	return props.itemMatch?.bucket === entry.value;
}

function percent(share) {
	return `${(share * 100).toFixed(share < 0.1 ? 1 : 0)}%`;
}
</script>
