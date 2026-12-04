<!-- License: MIT -->
<!-- The job runs and API calls of the range, newest first: TanStack Table for the columns and the sort, the shared virtual list
(shared/virtual_list.js, in a box of its own that scrolls) for the rows on screen, a page of rows at a time from DuckDB. A click opens the run.
One column says a job's wait in its queue, or a call's method and answer: a 4xx is amber, as a call it refused is not a failure. -->
<template>
	<div class="rounded-lg border border-outline-gray-2">
		<div class="flex items-center gap-2 border-b border-outline-gray-2 px-3 py-2">
			<span class="text-base font-medium text-ink-gray-9">{{ __("Runs and calls") }}</span>
			<span class="text-sm tabular-nums text-ink-gray-5" data-run-count>{{ count(total) }}</span>
		</div>
		<div class="grid border-b border-outline-gray-2 bg-surface-gray-1 px-3 py-2 text-sm text-ink-gray-5" :style="grid">
			<template v-for="header in table.getHeaderGroups()[0].headers" :key="header.id">
				<button
					v-if="header.column.getCanSort()"
					type="button"
					class="flex items-center gap-1 text-left"
					:class="header.column.columnDef.meta?.end ? 'justify-end' : ''"
					@click="header.column.toggleSorting()"
				>
					{{ header.column.columnDef.header }}
					<span v-if="header.column.getIsSorted()" aria-hidden="true">{{ header.column.getIsSorted() === "desc" ? "▾" : "▴" }}</span>
				</button>
				<span v-else :class="header.column.columnDef.meta?.end ? 'text-right' : ''">{{ header.column.columnDef.header }}</span>
			</template>
		</div>
		<p v-if="!rows.length && !busy" class="p-6 text-center text-sm text-ink-gray-5" data-empty>{{ __("No runs or calls match the filters.") }}</p>
		<VirtualList
			v-else
			class="h-[32rem] overflow-y-auto"
			:items="rows"
			:item-key="(row) => row.trace_id"
			:row-height="ROW_HEIGHT"
			:has-more="hasMore"
			:busy="busy"
			:failed="false"
			@more="emit('more')"
		>
			<template #default="{ rows: shown, totalSize }">
				<div class="relative" :style="{ height: totalSize + 'px' }">
					<div
						v-for="row in shown"
						:key="row.key"
						class="absolute inset-x-0 top-0 grid cursor-pointer items-center border-b border-outline-gray-1 px-3 text-base hover:bg-surface-gray-1"
						:class="row.item && row.item.trace_id === selected ? 'bg-surface-gray-2' : ''"
						:style="{ ...grid, height: ROW_HEIGHT + 'px', transform: `translateY(${row.start}px)` }"
						:data-run="row.item?.trace_id"
						@click="row.item && emit('select', row.item)"
					>
						<template v-if="row.item">
							<span class="text-sm tabular-nums text-ink-gray-7">{{ moment(row.item.started) }}</span>
							<span class="text-sm text-ink-gray-7">{{ row.item.kind === CALL ? __("API call") : __("Job") }}</span>
							<span class="min-w-0">
								<span class="block truncate text-ink-gray-9">{{ splitName(row.item.operation).short }}</span>
								<span class="block truncate text-xs text-ink-gray-5">{{ splitName(row.item.operation).module }}</span>
							</span>
							<span><Badge :theme="row.item.failed ? 'red' : 'green'" :label="row.item.failed ? __('Failed') : __('OK')" /></span>
							<span class="truncate text-sm text-ink-red-4">{{ row.item.error_type || "—" }}</span>
							<span class="text-right tabular-nums">{{ duration(row.item.duration_us) }}</span>
							<span v-if="row.item.kind === CALL" class="text-right text-sm tabular-nums" :class="statusColor(row.item)" data-status>
								{{ [row.item.http_method, row.item.http_status].filter(Boolean).join(" · ") || "—" }}
							</span>
							<span v-else class="text-right text-sm tabular-nums text-ink-gray-7">{{ __("wait {0}", [duration(row.item.wait_us)]) }}</span>
							<span>
								<Badge :theme="row.item.kind === CALL ? 'blue' : 'gray'" :label="startedByLabel(row.item.started_by)" />
							</span>
							<span class="text-right tabular-nums">{{ row.item.items ? count(row.item.items) : "—" }}</span>
						</template>
						<span v-else class="col-span-full text-sm text-ink-gray-5">{{ __("Loading…") }}</span>
					</div>
				</div>
			</template>
		</VirtualList>
	</div>
</template>

<script setup>
import { rowSortingFeature, tableFeatures, useTable } from "@tanstack/vue-table";
import { Badge } from "frappe-ui";
import { computed } from "vue";
import { __ } from "../../../shared/i18n.js";
import { VirtualList } from "../../../shared/virtual_list.js";
import { CALL } from "../lib/duck.js";
import { count, duration, moment, splitName } from "../lib/format.js";
import { startedByLabel } from "../lib/runs.js";

const props = defineProps({
	rows: { type: Array, required: true },
	total: { type: Number, default: 0 },
	hasMore: { type: Boolean, default: false },
	busy: { type: Boolean, default: false },
	// `{ id, desc }`: the column the runs are sorted on (duck.js `SORTS`).
	sort: { type: Object, required: true },
	selected: { type: String, default: null },
});
const emit = defineEmits(["more", "select", "update:sort"]);

const ROW_HEIGHT = 46;
const grid = { gridTemplateColumns: "10rem 4.5rem minmax(12rem, 2fr) 5rem minmax(8rem, 1fr) 6rem 7rem 7rem 4rem", columnGap: "0.75rem" };

const columns = [
	{ id: "started", header: __("Started") },
	{ id: "kind", header: __("Kind"), enableSorting: false },
	{ id: "operation", header: __("Operation") },
	{ id: "result", header: __("Result"), enableSorting: false },
	{ id: "error_type", header: __("Error type"), enableSorting: false },
	{ id: "duration", header: __("Duration"), meta: { end: true } },
	{ id: "wait", header: __("Wait · Status"), meta: { end: true } },
	{ id: "started_by", header: __("Started by"), enableSorting: false },
	{ id: "items", header: __("Items"), meta: { end: true } },
];

// A call's answer: amber for a 4xx (refused, not failed), red for a 5xx.
function statusColor(row) {
	if (row.http_status >= 500) return "text-ink-red-4";
	return row.refused ? "text-ink-amber-4" : "text-ink-gray-7";
}

// The sort is DuckDB's (`manualSorting`): the table only keeps which column and which way.
const table = useTable({
	features: tableFeatures({ rowSortingFeature }),
	columns,
	data: computed(() => props.rows),
	getRowId: (row) => row.trace_id,
	manualSorting: true,
	enableSortingRemoval: false,
	sortDescFirst: true,
	state: computed(() => ({ sorting: [props.sort] })),
	onSortingChange: (change) => {
		const [next] = typeof change === "function" ? change([props.sort]) : change;
		if (next) emit("update:sort", { id: next.id, desc: next.desc });
	},
});
</script>
