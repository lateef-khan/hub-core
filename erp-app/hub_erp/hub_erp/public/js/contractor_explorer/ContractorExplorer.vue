<template>
	<div
		ref="root"
		class="pe ce"
		:class="{ 'ce-side': side, 'ce-desk': desk, 'ce-pickable': pickable, 'ce-no-map': !showMap }"
		:style="{ '--pe-tray-space': (pickable ? traySpace(store) : 0) + 'px' }"
	>
		<div class="pe-main">
			<MapPanel
				v-if="showMap"
				class="ce-map"
				:points="mapPoints"
				:hovered="hovered"
				:origin="mapOrigin"
				heat
				@pick="showContractor"
				@hover="(id) => (hovered = id)"
			/>
			<div v-if="statusText" class="pe-status text-muted">
				{{ statusText }}
				<button v-if="activeSort" type="button" class="btn btn-xs btn-link" @click="useRanking">
					{{ __("Rank by the rule") }}
				</button>
			</div>
			<div v-if="desk" class="ce-tools">
				<div ref="columnsMenu" class="ce-columns">
					<button type="button" class="btn btn-xs btn-default" :aria-expanded="columnsOpen" @click="columnsOpen = !columnsOpen">
						{{ __("Columns") }} ▾
					</button>
					<div v-if="columnsOpen" class="ce-columns-menu" role="group" :aria-label="__('Columns')">
						<label v-for="column in columns" :key="column.id" class="ce-column-choice">
							<input
								type="checkbox"
								:checked="!prefs.hiddenColumns.includes(column.id)"
								:disabled="column.id === FIRST_COLUMN"
								@change="toggleColumn(column.id)"
							/>
							{{ column.header }}
						</label>
					</div>
				</div>
				<button v-if="mapPoints.length" type="button" class="btn btn-xs btn-default" @click="toggleMap">
					{{ prefs.mapHidden ? __("Show map") : __("Hide map") }}
				</button>
			</div>
			<VirtualList
				ref="list"
				class="pe-scroll"
				:items="entries"
				:item-key="(entry) => entry.key"
				:row-height="ROW_HEIGHT"
				:has-more="query.hasNextPage.value"
				:busy="query.isFetching.value"
				:failed="query.isFetchNextPageError.value"
				@more="query.fetchNextPage()"
			>
				<template #default="{ rows, totalSize }">
					<div class="pe-table" role="grid" :style="{ width: totalWidth + 'px' }">
						<div class="pe-head">
							<div class="pe-hrow" role="row">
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
									<div
										v-if="header.column.getCanResize()"
										class="pe-resizer"
										:class="{ 'pe-resizing': header.column.getIsResizing() }"
										role="separator"
										:aria-label="__('Resize {0}', [header.column.columnDef.header])"
										@mousedown.stop="header.getResizeHandler()($event)"
										@touchstart.stop="header.getResizeHandler()($event)"
										@click.stop
									></div>
								</div>
							</div>
							<div class="pe-hrow pe-filters" role="row">
								<div
									v-for="header in table.getHeaderGroups()[0].headers"
									:key="header.id"
									class="pe-th pe-fh"
									role="columnheader"
									:style="{ width: header.getSize() + 'px' }"
								>
									<input
										v-if="header.column.columnDef.meta.filterable"
										type="search"
										class="pe-filter form-control input-xs"
										:value="typed[header.column.id] || ''"
										:placeholder="__('Filter')"
										:aria-label="__('Filter {0}', [header.column.columnDef.header])"
										@input="texts.typeIn(header.column.id, $event.target.value)"
										@keydown.enter="texts.flush()"
									/>
								</div>
							</div>
						</div>
						<div class="pe-body" :style="{ height: totalSize + 'px' }">
							<div
								v-for="item in rows"
								:key="item.key"
								class="pe-tr"
								role="row"
								:class="{
									'ce-picked': tableRows[item.index] && tableRows[item.index].getIsSelected(),
									'ce-focus': entries[item.index] && entries[item.index].row.supplier === focused,
									'ce-hover': entries[item.index] && entries[item.index].row.supplier === hovered,
								}"
								:style="{ transform: `translateY(${item.start}px)`, height: item.size + 'px' }"
								@mouseenter="hovered = entries[item.index]?.row.supplier ?? null"
								@mouseleave="hovered = null"
							>
								<template v-if="entries[item.index]">
									<div
										v-for="cell in tableRows[item.index].getAllCells()"
										:key="cell.id"
										class="pe-td"
										role="gridcell"
										:class="{ 'pe-num': cell.column.columnDef.meta.numeric }"
										:style="{ width: cell.column.getSize() + 'px' }"
									>
										<input
											v-if="cell.column.id === SELECT"
											:type="single ? 'radio' : 'checkbox'"
											class="pe-check"
											:checked="tableRows[item.index].getIsSelected()"
											:aria-label="__('Pick {0}', [entries[item.index].row.supplier_name])"
											@change="tableRows[item.index].toggleSelected(true)"
											@click="unpick(item.index, $event)"
										/>
										<a v-else-if="cell.column.id === 'supplier_name'" :href="supplierLink(entries[item.index].row.supplier)">
											{{ cell.getValue() }}
										</a>
										<span v-else-if="cell.column.id === 'preferred'" v-show="cell.getValue()" class="indicator-pill blue ce-pill">
											{{ __("#{0}", [cell.getValue()]) }}
										</span>
										<span v-else-if="cell.column.id === 'left_out'" v-show="cell.getValue()" class="indicator-pill red ce-pill">
											{{ cell.getValue() }}
										</span>
										<span v-else-if="cell.column.id === 'serves_area'" v-show="cell.getValue()" class="indicator-pill green ce-pill">
											{{ __("serves {0}", [cell.getValue()]) }}
										</span>
										<span v-else-if="cell.column.id === 'has_skills'" v-show="cell.getValue()" class="indicator-pill green ce-pill">
											{{ __("has the skills") }}
										</span>
										<span v-else-if="cell.column.id === 'distance'">{{ distanceText(cell.getValue()) }}</span>
										<b v-else-if="cell.column.id === 'estimate'">{{ money(cell.getValue(), entries[item.index].row) }}</b>
										<span v-else-if="cell.column.columnDef.meta.fieldtype === 'Currency'">
											{{ money(cell.getValue(), entries[item.index].row) }}
										</span>
										<span v-else :title="cell.getValue()">{{ cell.getValue() }}</span>
									</div>
								</template>
								<div v-else class="pe-td pe-wide text-muted">{{ moreText }}</div>
							</div>
						</div>
					</div>
				</template>
				<template #empty>
					<div v-if="emptyText" class="pe-empty text-muted">{{ emptyText }}</div>
				</template>
			</VirtualList>
		</div>
		<PickedTray v-if="pickable && store.picks.size" :store="store" :label="__('Picked contractor')">
			<template #default="{ pick }">
				<div class="ce-pick">
					<b>{{ pick.supplier_name }}</b>
					<div v-if="pick.pricing" class="text-muted">{{ pick.pricing }}</div>
					<div v-if="pick.estimate !== null" class="ce-pick-estimate">
						{{ __("Estimate: {0}", [money(pick.estimate, pick)]) }}
						<div class="text-muted">{{ pick.estimate_basis }}</div>
					</div>
				</div>
			</template>
		</PickedTray>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import { useInfiniteQuery } from "@tanstack/vue-query";
import {
	FlexRender,
	columnResizingFeature,
	columnSizingFeature,
	rowSelectionFeature,
	rowSortingFeature,
	tableFeatures,
	useTable,
} from "@tanstack/vue-table";
import PickedTray from "../explorer_grid/PickedTray.vue";
import { columnTexts } from "../explorer_grid/column_filters.js";
import MapPanel from "../map/MapPanel.vue";
import VirtualList from "../virtual_list/VirtualList.vue";
import { nextPageParam } from "../virtual_list/paging.js";
import { applySelection, selectionOf, traySpace } from "../explorer_grid/picks.js";
import { MIN_COLUMN_WIDTH } from "../explorer_grid/columns.js";
import { call } from "../data/call.js";
import { DISTANCE, FIND_METHOD, pageKey, startSorting } from "./grid_keys.js";
import { loadPrefs, savePrefs } from "./layout_prefs.js";

// `store` is shared with the page or the dialog that mounted the grid: their filter controls write `filters`, and the
// dialog reads the pick (`picks`, a Map by supplier) for its Book visit button.
const props = defineProps({
	store: { type: Object, required: true },
	// The columns from `get_columns`, as `grid_keys.toColumns` shapes them.
	columns: { type: Array, required: true },
	// A tick box on each row and the Picked tray: in the dialog of a visit, where one contractor is picked.
	pickable: { type: Boolean, default: false },
});

const __ = window.__;
const ROW_HEIGHT = 33;
const SELECT = "select";
const SELECT_WIDTH = 36;
// Rows stay fresh for this long: going back to filters seen before asks the server nothing.
const FRESH_MS = 5 * 60 * 1000;
// A visit is booked with one contractor, so a new pick takes the place of the one before.
const single = true;
const CONTRACTOR = {
	keyOf: (row) => row.supplier,
	makePick: (row) => ({ ...row }),
	single,
};

// The map goes by the room the grid has, not by which screen it is on: beside the list when the grid is at least SIDE_MIN_WIDTH
// wide, above it when it is narrower (the Desk page on a small window, the Book visit dialog on a phone). Beside the map the
// list keeps about 630px, enough for the Contractor column and a few others without the sideways scroll taking over.
const SIDE_MIN_WIDTH = 1000;
const root = ref(null);
const width = ref(0);
const side = computed(() => width.value >= SIDE_MIN_WIDTH);
let sizeWatcher = null;

function measure() {
	width.value = root.value?.clientWidth ?? 0;
}

onMounted(() => {
	measure();
	sizeWatcher = new ResizeObserver(measure);
	sizeWatcher.observe(root.value);
});
onBeforeUnmount(() => sizeWatcher?.disconnect());

// The Desk page, not the dialog, has the toolbar (Hide map and Columns) and remembers the office's choices; the dialog
// always shows the map and its own columns.
const desk = !props.pickable;
const FIRST_COLUMN = "supplier_name";
const prefs = reactive(loadPrefs());
const columnsOpen = ref(false);
const columnsMenu = ref(null);

function toggleMap() {
	prefs.mapHidden = !prefs.mapHidden;
	savePrefs({ ...prefs });
}

function toggleColumn(id) {
	const hiding = !prefs.hiddenColumns.includes(id);

	prefs.hiddenColumns = hiding ? [...prefs.hiddenColumns, id] : prefs.hiddenColumns.filter((hidden) => hidden !== id);
	savePrefs({ ...prefs });

	if (!hiding) return;

	texts.drop(id);
	chosenSort.value = sorting.value.filter((sort) => sort.id !== id);
}

function closeColumns(event) {
	if (columnsOpen.value && !columnsMenu.value?.contains(event.target)) columnsOpen.value = false;
}

onMounted(() => document.addEventListener("click", closeColumns));
onBeforeUnmount(() => document.removeEventListener("click", closeColumns));

const features = tableFeatures({ rowSortingFeature, rowSelectionFeature, columnSizingFeature, columnResizingFeature });
// The columns the office has not hidden. The page's own choice only: the dialog always shows its columns.
const shownColumns = computed(() => (desk ? props.columns.filter((column) => !prefs.hiddenColumns.includes(column.id)) : props.columns));
const columnDefs = computed(() => [
	...(props.pickable
		? [
				{
					id: SELECT,
					header: "",
					size: SELECT_WIDTH,
					enableSorting: false,
					enableResizing: false,
					accessorFn: () => undefined,
					meta: { numeric: false, fieldtype: "" },
				},
			]
		: []),
	...shownColumns.value.map((column) => ({
		id: column.id,
		header: column.header,
		size: column.size,
		minSize: MIN_COLUMN_WIDTH,
		enableSorting: column.sortable,
		accessorFn: (entry) => (entry.row ? entry.row[column.id] : undefined),
		meta: column,
	})),
]);

// What the user typed under the headings (`typed`), and what has been sent on (`store.columnFilters`, a moment after the
// last key).
const typed = reactive({});
const texts = columnTexts(typed, (clean) => (props.store.columnFilters = clean));
const filters = computed(() => ({ ...props.store.filters, columns: props.store.columnFilters }));

// The server ranks the contractors; with a place to measure from, the rows start with the nearest first (`startSorting`),
// and a click on a heading sorts by that column instead. `chosenSort` is the user's own choice, null until there is one;
// a new place drops it, so the new place's nearest come first again.
const chosenSort = ref(null);
const sorting = computed(() => chosenSort.value ?? startSorting(props.store.filters, shownColumns.value.map((column) => column.id)));
const placeKey = computed(() => `${String(props.store.filters.near || "").trim()}|${props.store.filters.task || ""}`);
watch(placeKey, () => {
	chosenSort.value = null;
});

function useRanking() {
	chosenSort.value = [];
	scrollToTop();
}

const query = useInfiniteQuery({
	queryKey: computed(() => pageKey(filters.value, sorting.value, props.store.pageSize)),
	initialPageParam: 0,
	queryFn: ({ queryKey, pageParam, signal }) => {
		const [, , chosen, sort, pageSize] = queryKey;
		return call(FIND_METHOD, { filters: chosen, start: pageParam, page_length: pageSize, ...sort }, { signal });
	},
	getNextPageParam: nextPageParam,
	staleTime: FRESH_MS,
	// While other filters load, the rows on screen stay.
	placeholderData: (previous) => previous,
});

const pages = computed(() => query.data.value?.pages || []);
const entries = computed(() => pages.value.flatMap((page) => page.rows).map((row) => ({ key: row.key, row, parent: null })));
const selection = computed(() => selectionOf(props.store.picks, entries.value, CONTRACTOR.keyOf));

const table = useTable({
	features,
	columns: columnDefs,
	data: entries,
	getRowId: (entry) => entry.key,
	manualSorting: true,
	columnResizeMode: "onChange",
	enableRowSelection: () => props.pickable,
	enableMultiRowSelection: !single,
	state: computed(() => ({ sorting: sorting.value, rowSelection: selection.value })),
	onRowSelectionChange: (update) => {
		const before = selection.value;
		applySelection(props.store.picks, entries.value, before, typeof update === "function" ? update(before) : update, CONTRACTOR);
	},
	onSortingChange: (update) => {
		chosenSort.value = typeof update === "function" ? update(sorting.value) : update;
		scrollToTop();
	},
});
const tableRows = computed(() => table.getRowModel().rows);

// A second click on the picked contractor's round button takes the pick back, as a tick box would.
function unpick(index, event) {
	const row = entries.value[index]?.row;
	if (row && props.store.picks.has(row.supplier)) {
		event.preventDefault();
		props.store.picks.delete(row.supplier);
	}
}

const list = ref(null);

function scrollToTop() {
	list.value?.scrollToTop();
}

watch(() => JSON.stringify(filters.value), scrollToTop);

watch(
	() => pages.value[0]?.max_page_length,
	(limit) => {
		if (limit) props.store.maxPageLength = limit;
	},
	{ immediate: true }
);

const totalWidth = computed(() => table.getTotalSize());

// The map (beside the list or above it, see SIDE_MIN_WIDTH): the Near place (a typed address or postal code, else the
// visit) and the office of each contractor loaded so far. A click on an office marks its row and scrolls to it; in the
// dialog it picks that contractor too.
const NEAR = "near";
const unit = computed(() => pages.value[0]?.distance_unit || "km");
const focused = ref(null);
// The contractor under the mouse, on its row or its pin: both are lit. A row off screen is not drawn, so a pin lights its
// row only when the row is on screen; the list does not scroll to it, as it would jump while the mouse crosses the map.
const hovered = ref(null);
const mapOrigin = computed(() => (pages.value[0]?.origin ? NEAR : null));
const showMap = computed(() => mapPoints.value.length > 0 && !(desk && prefs.mapHidden));
const mapPoints = computed(() => {
	const first = pages.value[0];
	const points = [];
	if (first?.origin) {
		const label = props.store.filters.near || __("The visit");
		points.push({ id: NEAR, lat: first.origin.lat, lng: first.origin.lng, label, colour: "orange-dark" });
	}

	for (const { row } of entries.value) {
		if (row.lat == null || row.lng == null) continue;
		const label = row.distance == null ? row.supplier_name : `${row.supplier_name} · ${distanceText(row.distance)}`;
		points.push({ id: row.supplier, lat: row.lat, lng: row.lng, label });
	}

	return points;
});

function showContractor(supplier) {
	if (supplier === NEAR) return;
	focused.value = supplier;
	const index = entries.value.findIndex((entry) => entry.row.supplier === supplier);
	if (index < 0) return;
	list.value?.scrollToIndex(index, { align: "center" });
	if (props.pickable && !tableRows.value[index].getIsSelected()) tableRows.value[index].toggleSelected(true);
}

function distanceText(value) {
	return value === null || value === undefined || value === "" ? "" : `${value} ${unit.value}`;
}

// The sort in use, if any. Sorted by distance with no place found, the rows keep the ranking (a blank distance keeps its
// place, `explorer.sort_rows`), so the line says the ranking.
const activeSort = computed(() => {
	const sort = sorting.value[0];
	if (!sort || (sort.id === DISTANCE && !pages.value[0]?.origin)) return null;
	return sort;
});

// The line above the grid: the order in use, and what the ranking counted, so the user knows why the order is what it is.
const statusText = computed(() => {
	const first = pages.value[0];
	if (!first) return "";
	const { postal_code, territory, item_code, near } = props.store.filters;
	const area = [postal_code, territory].filter(Boolean).join(", ");
	if (near && first.near_found === false) {
		return __("{0} was not found on the map, so there are no distances · {1} contractors", [near, first.total]);
	}

	const place = near || __("the visit");
	const sort = activeSort.value;
	if (sort?.id === DISTANCE && !sort.desc) {
		return __("{0} contractors · sorted by distance from {1}, nearest first", [first.total, place]);
	}
	if (sort) {
		const header = props.columns.find((column) => column.id === sort.id)?.header || sort.id;
		const sorted = __("{0} contractors · sorted by {1}", [first.total, header]);
		return first.origin ? `${sorted} · ${__("distance from {0}", [place])}` : sorted;
	}

	const parts = [];
	if (area) parts.push(__("area {0}", [area]));
	if (item_code) parts.push(__("model {0}", [item_code]));
	parts.push(__("estimate for {0} h", [first.hours]));
	const ranked = __("{0} contractors · ranked by {1}", [first.total, parts.join(" · ")]);
	if (!first.origin) return ranked;

	return `${ranked} · ${__("distance from {0}", [place])}`;
});

// The page's Refresh button spins while this is true (explorer_grid/busy_button.js); the grid has no line for it.
watch(
	() => query.isFetching.value,
	(fetching) => {
		props.store.busy = fetching;
	},
	{ immediate: true }
);

const moreText = computed(() =>
	query.isFetchNextPageError.value ? __("The next rows could not be loaded. Scroll or use Refresh to try again.") : __("Loading more...")
);

const emptyText = computed(() => {
	if (query.isFetching.value || entries.value.length) return "";
	if (query.isError.value) return __("The contractors could not be loaded. Use Refresh to try again.");
	if (query.isPending.value) return "";
	if (!pages.value[0]?.group) return __("Name the Contractor Supplier Group in Support Settings first.");
	return __("No contractor matches.");
});

const sortMark = (state) => (state === "asc" ? "↑" : state === "desc" ? "↓" : "");
const ariaSort = (state) => (state === "asc" ? "ascending" : state === "desc" ? "descending" : undefined);
const supplierLink = (name) => `/app/supplier/${encodeURIComponent(name)}`;

function money(value, row) {
	if (value === null || value === undefined || value === "") return "";
	return format_currency(value, row.currency || undefined);
}

defineExpose({ query });
</script>

<style>
.ce .pe-tr.ce-picked {
	background: var(--bg-blue);
	box-shadow: inset 3px 0 0 var(--primary);
}
.ce-pill {
	overflow: hidden;
	text-overflow: ellipsis;
}
.ce-pick {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.ce-pick-estimate {
	margin-top: var(--margin-xs);
}
.ce .pe-tr.ce-hover {
	background: var(--subtle-fg, #f3f3f3);
}
.ce .pe-tr.ce-focus {
	box-shadow: inset 3px 0 0 var(--orange-500, #f59e0b);
}
.ce-map {
	height: 280px;
	min-height: 0;
	margin-bottom: var(--margin-sm);
	border: 1px solid var(--border-color);
	border-radius: var(--border-radius);
}
/* Room to spare (the page or the dialog, see SIDE_MIN_WIDTH): the status line across the top, the toolbar and the list on the
   left, the map on the right as tall as the list. With less room the map stays above the list. */
.ce-side .pe-main {
	display: grid;
	grid-template-columns: minmax(0, 1.7fr) minmax(0, 1fr);
	grid-template-rows: auto auto 1fr;
	grid-template-areas:
		"status status"
		"tools map"
		"list map";
	column-gap: var(--margin-md);
}
.ce-side.ce-no-map .pe-main {
	grid-template-columns: minmax(0, 1fr);
	grid-template-areas:
		"status"
		"tools"
		"list";
}
.ce-side .pe-status {
	grid-area: status;
}
.ce-tools {
	grid-area: tools;
	display: flex;
	justify-content: flex-end;
	align-items: center;
	gap: var(--margin-sm);
}
.ce-side .ce-map {
	grid-area: map;
	height: auto;
	min-height: 320px;
	margin-bottom: 0;
}
.ce-side .pe-scroll {
	grid-area: list;
}
.ce-desk.ce-side .pe-scroll {
	height: calc(100vh - 160px - var(--pe-tray-space, 0px));
}
.ce-columns {
	position: relative;
}
.ce-columns-menu {
	position: absolute;
	right: 0;
	top: 100%;
	z-index: 20;
	min-width: 200px;
	max-height: 60vh;
	overflow: auto;
	padding: var(--padding-sm);
	background: var(--fg-color);
	border: 1px solid var(--border-color);
	border-radius: var(--border-radius);
	box-shadow: var(--shadow-md);
}
.ce-column-choice {
	display: flex;
	align-items: center;
	gap: 6px;
	margin: 0;
	padding: 2px 0;
	font-weight: normal;
	white-space: nowrap;
}
/* The Contractor column stays in view while the other columns scroll sideways beside the map. In the dialog the round
   button is the first column, so the Contractor column sticks after it. */
.ce-side .pe-tr {
	--ce-row-bg: var(--fg-color);
}
.ce-side .pe-tr:hover,
.ce-side .pe-tr.ce-hover {
	--ce-row-bg: var(--subtle-fg, #f3f3f3);
}
.ce-side .pe-th:first-child,
.ce-side .pe-td:first-child {
	position: sticky;
	left: 0;
	z-index: 1;
	background: var(--ce-row-bg, var(--subtle-fg));
}
.ce-side.ce-pickable .pe-th:nth-child(2),
.ce-side.ce-pickable .pe-td:nth-child(2) {
	position: sticky;
	left: 36px;
	z-index: 1;
	background: var(--ce-row-bg, var(--subtle-fg));
}
.ce-side .pe-tr.ce-focus .pe-td:first-child {
	box-shadow: inset 3px 0 0 var(--orange-500, #f59e0b);
}
/* In a dialog the grid is as tall as the dialog allows, not the page. */
.ce-dialog .pe-scroll {
	height: max(200px, calc(min(60vh, 560px) - var(--pe-tray-space, 0px)));
	min-height: 0;
}
</style>
