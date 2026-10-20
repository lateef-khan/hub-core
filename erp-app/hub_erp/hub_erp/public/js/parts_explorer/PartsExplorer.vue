<template>
	<div class="pe">
		<div class="pe-status text-muted">
			<span>{{ statusText }}</span>
			<span v-if="query.isFetching.value" class="pe-busy">{{ __("Loading...") }}</span>
		</div>
		<div ref="scroller" class="pe-scroll">
			<div class="pe-table" role="treegrid" :style="{ width: totalWidth + 'px' }">
				<div class="pe-head" role="row">
					<div
						v-for="header in table.getHeaderGroups()[0].headers"
						:key="header.id"
						class="pe-th"
						role="columnheader"
						:aria-sort="ariaSort(header.column.getIsSorted())"
						:class="{ 'pe-num': header.column.columnDef.meta.numeric, 'pe-sortable': header.column.getCanSort() }"
						:style="{ width: header.getSize() + 'px' }"
						@click="header.column.getCanSort() && header.column.toggleSorting()"
					>
						<FlexRender :header="header" />
						<span class="pe-sort">{{ sortMark(header.column.getIsSorted()) }}</span>
					</div>
				</div>
				<div class="pe-body" :style="{ height: virtualizer.getTotalSize() + 'px' }">
					<div
						v-for="item in virtualizer.getVirtualItems()"
						:key="item.key"
						class="pe-tr"
						role="row"
						:class="rowClass(entries[item.index])"
						:aria-level="entries[item.index] ? entries[item.index].depth + 1 : undefined"
						:aria-expanded="ariaExpanded(entries[item.index])"
						:style="{ transform: `translateY(${item.start}px)`, height: item.size + 'px' }"
					>
						<template v-if="entries[item.index] && entries[item.index].loading">
							<div class="pe-td pe-wide text-muted" :style="{ paddingLeft: indent(entries[item.index].depth) + 'px' }">
								{{ __("Loading...") }}
							</div>
						</template>
						<template v-else-if="entries[item.index]">
							<div
								v-for="cell in tableRows[item.index].getAllCells()"
								:key="cell.id"
								class="pe-td"
								role="gridcell"
								:class="{ 'pe-num': cell.column.columnDef.meta.numeric }"
								:style="{ width: cell.column.getSize() + 'px' }"
							>
								<template v-if="cell.column.id === 'item_code'">
									<span class="pe-indent" :style="{ width: entries[item.index].depth * INDENT_PX + 'px' }"></span>
									<button
										v-if="canOpen(entries[item.index].row, pageHoldsChildren)"
										class="pe-toggle btn btn-xs btn-default"
										:aria-label="open[entries[item.index].key] ? __('Close') : __('Open')"
										@click="toggle(entries[item.index].row)"
									>
										{{ open[entries[item.index].key] ? "▾" : "▸" }}
									</button>
									<span v-else class="pe-toggle-gap"></span>
									<a :href="itemLink(entries[item.index].row.item_code)">{{ entries[item.index].row.item_code }}</a>
									<span v-if="entries[item.index].row.kind === 'machine'" class="indicator-pill blue pe-pill">{{ __("BOM") }}</span>
									<span v-if="entries[item.index].row.kind === 'alternative'" class="indicator-pill orange pe-pill">{{ __("Alt") }}</span>
								</template>
								<a v-else-if="cell.column.id === 'bom' && cell.getValue()" :href="docLink('BOM', cell.getValue())">
									{{ cell.getValue() }}
								</a>
								<a
									v-else-if="cell.column.columnDef.meta.fieldtype === 'Link' && cell.getValue()"
									:href="docLink(cell.column.columnDef.meta.options, cell.getValue())"
								>
									{{ cell.getValue() }}
								</a>
								<span v-else :class="valueClass(cell, entries[item.index].row)">{{ cellText(cell) }}</span>
							</div>
						</template>
						<div v-else class="pe-td pe-wide text-muted">{{ moreText }}</div>
					</div>
				</div>
			</div>
			<div v-if="emptyText" class="pe-empty text-muted">{{ emptyText }}</div>
		</div>
	</div>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue";
import { useInfiniteQuery, useQueryClient } from "@tanstack/vue-query";
import { useVirtualizer } from "@tanstack/vue-virtual";
import { FlexRender, columnSizingFeature, rowSortingFeature, tableFeatures, useTable } from "@tanstack/vue-table";
import { numberText } from "./columns.js";
import { needsNextPage, nextPageParam } from "./paging.js";
import { childFilters, childrenKey, cleanFilters, pageKey, sortArgs } from "./query_keys.js";
import { LOADING, canOpen, flatten, nodeOf } from "./tree.js";

// `store` is shared with the Desk page: its filter controls write `filters` and the Rows per call dialog writes
// `pageSize`; the grid writes back `maxPageLength` (the site's limit) for the dialog.
const props = defineProps({
	store: { type: Object, required: true },
	// The columns from `get_columns`, as `columns.toColumns` shapes them.
	columns: { type: Array, required: true },
});

const __ = window.__;
const API = "hub_erp.parts_explorer.api";
const ROW_HEIGHT = 33;
const INDENT_PX = 18;
// Rows stay fresh for this long: scrolling back or opening a node again asks the server nothing.
const FRESH_MS = 5 * 60 * 1000;
const queryClient = useQueryClient();

const features = tableFeatures({ rowSortingFeature, columnSizingFeature });
const columnDefs = props.columns.map((column) => ({
	id: column.id,
	header: column.header,
	size: column.size,
	enableSorting: column.sortable,
	accessorFn: (entry) => (entry.row ? entry.row[column.id] : undefined),
	meta: column,
}));

// The server sorts. The sort is part of the page query's key, so a sort seen before comes from the cache.
const sorting = ref([]);
// The rows the user opened ({row key: true}), and the rows under them ({row key: rows | LOADING}).
const open = reactive({});
const children = reactive({});
let generation = 0;

const query = useInfiniteQuery({
	queryKey: computed(() => pageKey(props.store.filters, sorting.value, props.store.pageSize)),
	initialPageParam: 0,
	queryFn: ({ queryKey, pageParam }) => {
		const [, , filters, sort, pageSize] = queryKey;
		return frappe.xcall(`${API}.get_page`, { filters, start: pageParam, page_length: pageSize, ...sort });
	},
	getNextPageParam: nextPageParam,
	staleTime: FRESH_MS,
	// While another filter or sort loads, the rows on screen stay.
	placeholderData: (previous) => previous,
});

const pages = computed(() => query.data.value?.pages || []);
const topRows = computed(() => pages.value.flatMap((page) => page.rows));
// `total` counts top rows, so a page that holds the rows under each top row is counted by its top rows too.
const topCount = computed(() => topRows.value.filter((row) => !row.indent).length);
const total = computed(() => pages.value[0]?.total ?? 0);
const pageHoldsChildren = computed(() => !!pages.value[0]?.expanded);
const entries = computed(() => flatten(topRows.value, children, open));

const table = useTable({
	features,
	columns: columnDefs,
	data: entries,
	getRowId: (entry) => entry.key,
	manualSorting: true,
	state: computed(() => ({ sorting: sorting.value })),
	onSortingChange: (update) => {
		sorting.value = typeof update === "function" ? update(sorting.value) : update;
		scrollToTop();
	},
});
const tableRows = computed(() => table.getRowModel().rows);

const scroller = ref(null);
const virtualizer = useVirtualizer(
	computed(() => ({
		count: entries.value.length + (query.hasNextPage.value ? 1 : 0),
		getScrollElement: () => scroller.value,
		estimateSize: () => ROW_HEIGHT,
		getItemKey: (index) => (index < entries.value.length ? entries.value[index].key : "more"),
		overscan: 12,
	}))
);

// The index of the last row the virtualizer draws. It changes when the user scrolls, and when rows arrive.
const lastDrawn = computed(() => {
	const drawn = virtualizer.value.getVirtualItems();
	return drawn.length ? drawn[drawn.length - 1].index : -1;
});

// Ask for the next page when the drawn rows reach the end of what is loaded. Also when the rows do not fill the
// screen yet, or a page just arrived and the user is still at the end.
watch(
	() => [lastDrawn.value, entries.value.length, query.hasNextPage.value, query.isFetching.value],
	([drawn], previous) => {
		const wanted = needsNextPage({
			lastDrawn: drawn,
			rowCount: entries.value.length,
			hasNextPage: query.hasNextPage.value,
			busy: query.isFetching.value,
			failed: query.isFetchNextPageError.value,
			scrolled: !previous || drawn !== previous[0],
		});
		if (wanted) query.fetchNextPage();
	}
);

function scrollToTop() {
	if (scroller.value) scroller.value.scrollTop = 0;
}

// Another warehouse or Show disabled changes the rows under a row, and a new list starts at its top, so every row is
// closed. The rows come back from the cache when the user opens them again under filters seen before. Refresh
// (`store.refreshes`) forgets the cache, so it closes them too.
watch(
	() => [JSON.stringify(cleanFilters(props.store.filters)), props.store.refreshes],
	() => {
		generation++;
		for (const key of Object.keys(open)) delete open[key];
		for (const key of Object.keys(children)) delete children[key];
		scrollToTop();
	}
);

watch(
	() => pages.value[0]?.max_page_length,
	(limit) => {
		if (limit) props.store.maxPageLength = limit;
	},
	{ immediate: true }
);

async function toggle(row) {
	if (open[row.key]) {
		open[row.key] = false;
		return;
	}
	open[row.key] = true;
	if (Array.isArray(children[row.key])) return;
	children[row.key] = LOADING;
	const started = generation;
	try {
		const found = await queryClient.fetchQuery({
			queryKey: childrenKey(row, props.store.filters),
			queryFn: () =>
				frappe.xcall(`${API}.get_children`, {
					node: nodeOf(row),
					filters: childFilters(props.store.filters),
				}),
			staleTime: FRESH_MS,
		});
		if (started !== generation) return;
		// The server's "Loading..." rows stand for rows the old grid fetched later: this grid asks when a row opens.
		children[row.key] = found.filter((child) => child.kind !== "placeholder");
	} catch (error) {
		if (started !== generation) return;
		delete children[row.key];
		open[row.key] = false;
	}
}

const totalWidth = computed(() => props.columns.reduce((sum, column) => sum + column.size, 0));

const statusText = computed(() => {
	const warehouse = pages.value[0]?.stock_warehouse;
	const stock = warehouse
		? __("Stock is counted in {0} and the warehouses under it.", [warehouse])
		: __("Stock is counted in every warehouse.");
	return `${__("{0} of {1} loaded", [numberText(topCount.value), numberText(total.value)])}. ${stock}`;
});

const moreText = computed(() =>
	query.isFetchNextPageError.value ? __("The next rows could not be loaded. Scroll or use Refresh to try again.") : __("Loading more...")
);

const emptyText = computed(() => {
	if (query.isFetching.value || entries.value.length) return "";
	if (query.isError.value) return __("The parts could not be loaded. Use Refresh to try again.");
	if (query.isPending.value) return "";
	const filters = cleanFilters(props.store.filters);
	const named = (props.store.extraFilters || []).filter((field) => filters[field.fieldname]);
	if (named.length && !filters.bom) {
		return __("Choose a BOM to use the {0} filter.", [named.map((field) => field.label).join(", ")]);
	}
	return __("No parts match.");
});

const sortMark = (state) => (state === "asc" ? "↑" : state === "desc" ? "↓" : "");
const ariaSort = (state) => (state === "asc" ? "ascending" : state === "desc" ? "descending" : undefined);
const ariaExpanded = (entry) => (entry && entry.row && canOpen(entry.row, pageHoldsChildren.value) ? !!open[entry.key] : undefined);
const indent = (depth) => depth * INDENT_PX + 22;
const docLink = (doctype, name) => `/app/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}`;
const itemLink = (code) => docLink("Item", code);

function cellText(cell) {
	const value = cell.getValue();
	const { fieldtype } = cell.column.columnDef.meta;
	if (value === null || value === undefined || value === "") return "";
	if (fieldtype === "Currency") return format_currency(value);
	if (fieldtype === "Check") return value ? "✓" : "";
	if (["Float", "Int", "Percent"].includes(fieldtype)) return numberText(value);
	return value;
}

// Short stock is red, as in the report.
function valueClass(cell, row) {
	const id = cell.column.id;
	return { "pe-short": (id === "back_order" && row.back_order > 0) || (id === "available" && row.available < 0) };
}

function rowClass(entry) {
	if (!entry) return "pe-loader";
	return { "pe-child": entry.depth > 0 };
}

defineExpose({ query });
</script>

<style>
.pe {
	display: flex;
	flex-direction: column;
	gap: var(--margin-sm);
}
.pe-status {
	display: flex;
	justify-content: space-between;
	font-size: var(--text-sm);
}
.pe-scroll {
	position: relative;
	height: calc(100vh - 250px);
	min-height: 320px;
	overflow: auto;
	border: 1px solid var(--border-color);
	border-radius: var(--border-radius-md);
	background: var(--fg-color);
}
.pe-table {
	min-width: 100%;
	font-size: var(--text-sm);
	color: var(--text-color);
}
.pe-head {
	display: flex;
	position: sticky;
	top: 0;
	z-index: 2;
	background: var(--subtle-fg);
	border-bottom: 1px solid var(--border-color);
	color: var(--text-muted);
	font-weight: 500;
}
.pe-th,
.pe-td {
	flex: none;
	display: flex;
	align-items: center;
	gap: 4px;
	padding: 0 var(--padding-sm);
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
	border-right: 1px solid var(--border-color);
}
.pe-th {
	height: 33px;
	user-select: none;
}
.pe-sortable {
	cursor: pointer;
}
.pe-num {
	justify-content: flex-end;
	font-variant-numeric: tabular-nums;
}
.pe-body {
	position: relative;
}
.pe-tr {
	position: absolute;
	top: 0;
	left: 0;
	right: 0;
	display: flex;
	border-bottom: 1px solid var(--border-color);
}
.pe-tr:hover {
	background: var(--highlight-color, var(--subtle-fg));
}
.pe-child {
	background: var(--subtle-accent);
}
.pe-indent,
.pe-toggle-gap {
	display: inline-block;
	flex: none;
}
.pe-toggle-gap {
	width: 22px;
}
.pe-toggle {
	flex: none;
	width: 22px;
	height: 20px;
	padding: 0;
	line-height: 1;
}
.pe-pill {
	margin-left: 4px;
}
.pe-short {
	color: var(--red-500);
}
.pe-wide {
	width: 100%;
	border-right: 0;
}
.pe-empty {
	position: absolute;
	top: 80px;
	left: 0;
	right: 0;
	text-align: center;
}
</style>
