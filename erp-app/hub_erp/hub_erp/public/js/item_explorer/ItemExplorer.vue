<template>
	<div class="pe" :style="{ '--pe-tray-space': traySpace(store) + 'px' }">
		<div class="pe-main">
			<div v-if="statusText || busy" class="pe-status text-muted">
				<span v-if="statusText">{{ statusText }}</span>
				<span v-if="busy" class="pe-busy">{{ __("Loading...") }}</span>
			</div>
			<div v-if="comparing && chips.some((chip) => chip.count)" class="pe-compare">
				<div class="pe-chips">
					<button
						v-for="chip in chips"
						:key="chip.kind"
						class="btn btn-xs pe-chip"
						:class="[`pe-chip-${chip.colour}`, { active: changeFilter === chip.kind }]"
						:disabled="!chip.count"
						:aria-pressed="changeFilter === chip.kind"
						@click="toggleChange(chip.kind)"
					>
						{{ chip.text }}
					</button>
				</div>
				<details v-if="bomFields.length" class="pe-header-diff">
					<summary>{{ __("{0} fields of the BOM itself differ", [bomFields.length]) }}</summary>
					<table class="table table-bordered">
						<thead>
							<tr>
								<th></th>
								<th>{{ props.store.filters.compare_with }}</th>
								<th>{{ props.store.filters.bom }}</th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="field in bomFields" :key="field.fieldname">
								<td>{{ field.label }}</td>
								<td>{{ field.older }}</td>
								<td>{{ field.newer }}</td>
							</tr>
						</tbody>
					</table>
				</details>
			</div>
			<div ref="scroller" class="pe-scroll">
				<div class="pe-table" role="treegrid" :style="{ width: totalWidth + 'px' }">
					<div class="pe-head">
						<div class="pe-hrow" role="row">
							<div
								v-for="header in table.getHeaderGroups()[0].headers"
								:key="header.id"
								class="pe-th"
								role="columnheader"
								:aria-sort="comparing ? undefined : ariaSort(header.column.getIsSorted())"
								:class="{ 'pe-num': header.column.columnDef.meta.numeric, 'pe-sortable': header.column.getCanSort() }"
								:style="{ width: header.getSize() + 'px' }"
								@click="header.column.getCanSort() && header.column.toggleSorting()"
							>
								<FlexRender :header="header" />
								<span class="pe-sort">{{ comparing ? "" : sortMark(header.column.getIsSorted()) }}</span>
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
									@input="typeIn(header.column.id, $event.target.value)"
									@keydown.enter="sendTexts.flush()"
								/>
							</div>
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
									:class="cellClass(cell, entries[item.index].row)"
									:style="{ width: cell.column.getSize() + 'px' }"
								>
									<input
										v-if="cell.column.id === SELECT"
										type="checkbox"
										class="pe-check"
										:checked="tableRows[item.index].getIsSelected()"
										:aria-label="__('Pick {0}', [entries[item.index].row.item_code])"
										@change="tableRows[item.index].toggleSelected()"
									/>
									<template v-else-if="cell.column.id === 'item_code'">
										<span class="pe-indent" :style="{ width: entries[item.index].depth * INDENT_PX + 'px' }"></span>
										<button
											v-if="canOpen(entries[item.index].row)"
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
										<button
											v-if="gridHint(entries[item.index].row)"
											class="indicator-pill yellow pe-pill pe-alt-hint"
											:title="gridHintTitle(entries[item.index].row)"
											@click.stop="showAlternative(entries[item.index])"
										>
											{{ rowHintText(gridHint(entries[item.index].row), __) }}
										</button>
										<button
											v-if="entries[item.index].row.drawing"
											class="btn btn-xs btn-default pe-drawing"
											:title="__('Open the drawing of {0}', [entries[item.index].row.bom])"
											:aria-label="__('Open the drawing of {0}', [entries[item.index].row.bom])"
											@click.stop="store.onOpenDrawing && store.onOpenDrawing(entries[item.index].row)"
										>
											<svg class="pe-drawing-icon" viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">
												<rect x="1.5" y="2.5" width="13" height="11" rx="1.5" />
												<circle cx="5.5" cy="6.5" r="1.3" />
												<path d="M2 12l4-3.5 3 2.5 2-1.5 3 2.5" />
											</svg>
										</button>
									</template>
									<span
										v-else-if="cell.column.id === CHANGE_COLUMN"
										class="pe-change-label"
										:title="changeTitle(entries[item.index].row)"
									>
										{{ changeLabel(entries[item.index].row) }}
									</span>
									<span v-else-if="isEdited(entries[item.index].row, cell.column.id)" class="pe-edit">
										<span class="pe-was">{{ previousText(cell, entries[item.index].row) }}</span> →
										{{ cellText(cell) }}
									</span>
									<span v-else-if="cell.column.columnDef.meta.fieldtype === 'Attachments'" class="pe-files">
										<a
											v-for="file in entries[item.index].row.attachments"
											:key="file.url"
											class="pe-file"
											:href="file.url"
											target="_blank"
											rel="noopener"
											:title="file.name"
											@click.prevent="openFiles(entries[item.index].row, file.url)"
										>
											<img v-if="file.image && file.src" class="pe-thumb" :src="file.src" :alt="file.name" loading="lazy" />
											<span v-else class="pe-file-icon">{{ extensionOf(file.name) }}</span>
										</a>
										<button
											v-if="moreCount(entries[item.index].row)"
											class="pe-more"
											:title="__('Show all files')"
											@click="openFiles(entries[item.index].row)"
										>
											+{{ moreCount(entries[item.index].row) }}
										</button>
									</span>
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
		<PickedTray v-if="store.picks.size" :store="store" :label="__('Picked items')">
			<template #head>
				<div class="pe-part">
					<span>{{ __("Item") }}</span>
					<span>{{ __("Item Name") }}</span>
					<span class="pe-part-num">{{ __("Qty") }}</span>
					<span>{{ __("UOM") }}</span>
					<span class="pe-part-num">{{ __("Available") }}</span>
				</div>
			</template>
			<template #default="{ pick }">
				<div class="pe-part">
					<span class="pe-part-code">
						<b>{{ pick.item_code }}</b>
						<span
							v-if="pick.source.alternative_of"
							class="indicator-pill orange pe-pill"
							:title="__('alternative for {0}', [pick.source.alternative_of])"
						>
							{{ __("Alt") }}
						</span>
					</span>
					<span class="pe-part-name" :title="pick.item_name">{{ pick.item_name }}</span>
					<input
						class="form-control input-xs pe-part-qty"
						:class="{ invalid: !(pick.qty > 0) }"
						type="number"
						min="0"
						step="any"
						:value="pick.qty"
						:aria-label="__('Qty')"
						@change="changeQty(pick.item_code, $event.target.value)"
					/>
					<span class="text-muted">{{ pick.stock_uom }}</span>
					<span class="pe-part-num" :class="{ 'pe-short': pick.available !== null && pick.available < pick.qty }">
						{{ pick.available === null ? "" : numberText(pick.available) }}
					</span>
				</div>
				<div v-if="undoable(pick)" class="pe-hint pe-hint-green">
					<span>{{ __("Swapped from {0}. Qty kept.", [lastSwap.swap.from.item_code]) }}</span>
					<button class="btn btn-default btn-xs" @click="undo">{{ __("Undo") }}</button>
				</div>
				<div v-else-if="hints.get(pick.item_code)" class="pe-hint" :class="hintClass(hints.get(pick.item_code))">
					<span class="pe-hint-text">{{ hints.get(pick.item_code).text }}</span>
					<b v-if="hints.get(pick.item_code).backorder">{{ hints.get(pick.item_code).backorder }}</b>
					<button
						v-if="hints.get(pick.item_code).hint.kind === 'swap'"
						class="btn btn-default btn-xs"
						@click="swap(pick, hints.get(pick.item_code).hint.alternative)"
					>
						{{ __("Swap to {0}", [hints.get(pick.item_code).hint.alternative.item_code]) }}
					</button>
				</div>
				<div v-if="quoted(pick.item_code)" class="pe-part-quote" :class="{ 'pe-covered': quoted(pick.item_code).covered }">
					{{ quoteLine(pick.item_code) }}
				</div>
			</template>
			<template #chips="{ open: openSheet }">
				<button v-if="hintCount.alternative" class="pe-bar-chip pe-bar-chip-yellow" @click="openSheet">
					{{ __("{0} out of stock: use alt", [hintCount.alternative]) }}
				</button>
				<button v-if="hintCount.backorder" class="pe-bar-chip pe-bar-chip-red" @click="openSheet">
					{{ __("{0} backorder", [hintCount.backorder]) }}
				</button>
			</template>
			<template v-if="store.makeTargets.length" #actions>
				<div ref="makeMenu" class="pe-make">
					<button class="btn btn-primary btn-sm" :aria-expanded="makeOpen" @click="makeOpen = !makeOpen">{{ __("Make") }} ▾</button>
					<div v-if="makeOpen" class="dropdown-menu pe-make-menu" role="menu">
						<a v-for="doctype in store.makeTargets" :key="doctype" class="dropdown-item" href="#" role="menuitem" @click.prevent="make(doctype)">
							{{ __(doctype) }}
						</a>
					</div>
				</div>
			</template>
		</PickedTray>
		<FileViewer
			v-if="viewer"
			:item-code="viewer.itemCode"
			:files="viewer.files"
			:index="viewer.index"
			:loading="viewer.loading"
			@close="closeViewer"
			@step="stepViewer"
		/>
	</div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from "vue";
import { useInfiniteQuery, useQueryClient } from "@tanstack/vue-query";
import { useVirtualizer } from "@tanstack/vue-virtual";
import {
	FlexRender,
	columnResizingFeature,
	columnSizingFeature,
	rowSelectionFeature,
	rowSortingFeature,
	tableFeatures,
	useTable,
} from "@tanstack/vue-table";
import FileViewer from "./FileViewer.vue";
import PickedTray from "../explorer_grid/PickedTray.vue";
import { extensionOf, moreCount } from "./attachments.js";
import { FILTER_DELAY_MS, cleanTexts, debounce } from "../explorer_grid/column_filters.js";
import { lineOnlyLabels } from "./column_filters.js";
import { MIN_COLUMN_WIDTH } from "../explorer_grid/columns.js";
import { numberText, visibleColumns } from "./columns.js";
import { CHANGES, CHANGE_COLUMN, allOfKindLoaded, changeChips, changedFields, isComparing, isEdited, isStruck, keepChange } from "./compare.js";
import { focusIndex } from "./drawing_link.js";
import { applySelection, selectionOf, setQty, swapPick, undoSwap } from "./picks.js";
import { hintCounts, pickHint, pickHintText, rowHint, rowHintText } from "./stock_hint.js";
import { traySpace } from "../explorer_grid/picks.js";
import { lineText } from "./picker.js";
import { needsNextPage, nextPageParam, showsBusyLine } from "../explorer_grid/paging.js";
import { childFilters, childrenKey, cleanFilters, isCompareKey, pageKey } from "./query_keys.js";
import { LOADING, canOpen, flatten, nodeOf } from "./tree.js";
import { openState, stepIndex, withFiles } from "./viewer.js";

// `store` is shared with the Desk page: its filter controls write `filters` and the Rows per call dialog writes
// `pageSize`; the grid writes back `maxPageLength` (the site's limit) for the dialog. The picks (a Map by item code)
// are in the store too: the Make buttons of the page read them.
const props = defineProps({
	store: { type: Object, required: true },
	// The columns from `get_columns`, as `columns.toColumns` shapes them.
	columns: { type: Array, required: true },
});

const __ = window.__;
const API = "hub_erp.item_explorer.api";
const ROW_HEIGHT = 33;
// The tick column.
const SELECT = "select";
const SELECT_WIDTH = 36;
const INDENT_PX = 18;
// Rows stay fresh for this long: scrolling back or opening a node again asks the server nothing.
const FRESH_MS = 5 * 60 * 1000;
const queryClient = useQueryClient();

const features = tableFeatures({ rowSortingFeature, rowSelectionFeature, columnSizingFeature, columnResizingFeature });
// A compare adds the Change column. It comes in its own order, so it is not sorted.
const comparing = computed(() => isComparing(props.store.filters));
const shownColumns = computed(() => visibleColumns(props.columns, comparing.value));
const columnDefs = computed(() => [
	{
		id: SELECT,
		header: "",
		size: SELECT_WIDTH,
		enableSorting: false,
		enableResizing: false,
		accessorFn: () => undefined,
		meta: { numeric: false, fieldtype: "" },
	},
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

// The file viewer a click on a small picture or on "+N" opens (viewer.js), or null. It shows the row's few files at once
// and the Item's whole list when the server answers.
const viewer = ref(null);

let viewerOpenings = 0;

async function openFiles(row, url = "") {
	const opening = ++viewerOpenings;
	viewer.value = openState(row, url);
	let files = [];
	try {
		files = await frappe.xcall(`${API}.get_files`, { item_code: row.item_code });
	} catch {
		// The row's few files stay on show.
	}
	// Not if the user closed it, or opened another one, meanwhile.
	if (viewer.value && opening === viewerOpenings) viewer.value = withFiles(viewer.value, files);
}

function closeViewer() {
	viewerOpenings++;
	viewer.value = null;
}

function stepViewer(step) {
	const state = viewer.value;
	if (state) viewer.value = { ...state, index: stepIndex(state.index, state.files.length, step), wantsMore: false };
}

// What the user typed under the headings (`typed`), and what has been sent on (`store.columnFilters`, a moment after the
// last key). The filters of a call are the page's controls and those texts.
const typed = reactive({});
const sendTexts = debounce(() => {
	props.store.columnFilters = cleanTexts(typed);
}, FILTER_DELAY_MS);
const filters = computed(() => ({ ...props.store.filters, columns: props.store.columnFilters }));

function typeIn(column, text) {
	typed[column] = text;
	sendTexts();
}

// The server sorts. The sort is part of the page query's key, so a sort seen before comes from the cache.
const sorting = ref([]);
// The kind of change a chip picked ("" shows all), in a compare.
const changeFilter = ref("");
// The rows the user opened ({row key: true}), and the rows under them ({row key: rows | LOADING}).
const open = reactive({});
const children = reactive({});
let generation = 0;

const query = useInfiniteQuery({
	queryKey: computed(() => pageKey(filters.value, sorting.value, props.store.pageSize)),
	initialPageParam: 0,
	queryFn: ({ queryKey, pageParam }) => {
		const [, , filters, sort, pageSize] = queryKey;
		return frappe.xcall(`${API}.get_page`, { filters, start: pageParam, page_length: pageSize, ...sort });
	},
	getNextPageParam: nextPageParam,
	staleTime: FRESH_MS,
	// While another filter or sort loads, the rows on screen stay. Not into or out of a compare: they would not be its rows.
	placeholderData: (previous, previousQuery) =>
		comparing.value || isCompareKey(previousQuery?.queryKey) ? undefined : previous,
});

const pages = computed(() => query.data.value?.pages || []);
const topRows = computed(() => pages.value.flatMap((page) => page.rows));
// A compare: the fields of the BOM itself that differ (quantity, costs and so on).
const bomFields = computed(() => pages.value[0]?.header || []);
const entries = computed(() => keepChange(flatten(topRows.value, children, open), comparing.value ? changeFilter.value : ""));
// Whether there are rows to load: with a chip picked, not once all rows of its kind are loaded.
const hasMore = computed(
	() =>
		query.hasNextPage.value &&
		!(comparing.value && allOfKindLoaded(topRows.value, changeFilter.value, pages.value[0]?.changes))
);
// A row is ticked when its part is picked, whichever row of the part the user ticked: a sort, a refresh or rows
// that come and go as the user scrolls leave the picks alone.
const selection = computed(() => selectionOf(props.store.picks, entries.value));

// The quantity is typed in the tray and not in the grid: the grid draws only the rows on screen. An empty box is not a
// quantity, so it stays invalid until the user types one.
function changeQty(itemCode, text) {
	setQty(props.store.picks, itemCode, text === "" ? NaN : Number(text));
}
// The picker's quote (picker.js) says, under a picked item, whether it is covered and what the customer pays.
const quoted = (itemCode) => props.store.quote && props.store.quote.lines[itemCode];
const quoteLine = (itemCode) =>
	lineText(quoted(itemCode), (amount) => format_currency(amount, props.store.quote.currency), __);

// The hint under each pick its stock cannot fill (stock_hint.js), by item code, and the bar's counts of them.
const hints = computed(() => {
	const found = new Map();
	for (const pick of props.store.picks.values()) {
		const hint = pickHint(pick, props.store.picks);
		if (hint) found.set(pick.item_code, { hint, ...pickHintText(hint, pick.qty, __) });
	}
	return found;
});
const hintCount = computed(() => hintCounts(props.store.picks));
const hintClass = (shown) => (shown.hint.kind === "short" ? "pe-hint-red" : "pe-hint-yellow");

// The last Swap, and the picks just after it: Undo shows until the picks change again.
const lastSwap = ref(null);
const picksNow = () => JSON.stringify([...props.store.picks.values()].map((pick) => [pick.item_code, pick.qty]));
const undoable = (pick) => !!lastSwap.value && lastSwap.value.swap.to === pick.item_code && lastSwap.value.after === picksNow();

function swap(pick, alternative) {
	const done = swapPick(props.store.picks, pick.item_code, alternative);
	lastSwap.value = { swap: done, after: picksNow() };
}

function undo() {
	undoSwap(props.store.picks, lastSwap.value.swap);
	lastSwap.value = null;
}

// The page's Make menu, in the tray's bar (`store.makeTargets`, `store.onMake`). A click anywhere else closes it.
const makeOpen = ref(false);
const makeMenu = ref(null);
const closeMake = (event) => {
	if (makeMenu.value && !makeMenu.value.contains(event.target)) makeOpen.value = false;
};
document.addEventListener("click", closeMake);
onBeforeUnmount(() => document.removeEventListener("click", closeMake));

function make(doctype) {
	makeOpen.value = false;
	props.store.onMake(doctype);
}

const table = useTable({
	features,
	columns: columnDefs,
	data: entries,
	getRowId: (entry) => entry.key,
	manualSorting: true,
	enableSorting: computed(() => !comparing.value),
	// The cells follow the pointer while the user drags the edge of a heading.
	columnResizeMode: "onChange",
	enableRowSelection: (tableRow) => !!tableRow.original.row,
	state: computed(() => ({ sorting: sorting.value, rowSelection: selection.value })),
	onRowSelectionChange: (update) => {
		const before = selection.value;
		const { rows } = applySelection(props.store.picks, entries.value, before, typeof update === "function" ? update(before) : update);
		// The Drawing pane flies the drawing to the callout of a row that was just ticked.
		if (rows.length && props.store.onPick) props.store.onPick(rows);
	},
	onSortingChange: (update) => {
		sorting.value = typeof update === "function" ? update(sorting.value) : update;
		scrollToTop();
	},
});
const tableRows = computed(() => table.getRowModel().rows);

const scroller = ref(null);
const virtualizer = useVirtualizer(
	computed(() => ({
		count: entries.value.length + (hasMore.value ? 1 : 0),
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
	() => [lastDrawn.value, entries.value.length, hasMore.value, query.isFetching.value],
	([drawn], previous) => {
		const wanted = needsNextPage({
			lastDrawn: drawn,
			rowCount: entries.value.length,
			hasNextPage: hasMore.value,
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

// The Drawing pane asks for the rows of a callout's BOM lines (`store.focus`). They are drawn highlighted (see `rowClass`).
// Unless the user ticked the row, the list scrolls to the first of them. A row that is not loaded yet is looked for: the
// next pages are read until it comes, or there are none left (`store.focusFound` says false then).
const drawnBomItems = computed(() => new Set(props.store.focus ? props.store.focus.bomItems : []));
let scrolledFor = 0;
watch(
	() => [props.store.focus, entries.value, hasMore.value, query.isFetching.value],
	([focus]) => {
		if (!focus || !focus.bomItems.length) return;
		const at = focusIndex(entries.value, focus.bomItems);
		if (at >= 0) {
			if (focus.scroll && scrolledFor !== focus.id) virtualizer.value.scrollToIndex(at, { align: "center" });
			scrolledFor = focus.id;
			props.store.focusFound = true;
		} else if (query.isFetching.value) {
			// wait for the rows on their way
		} else if (hasMore.value && !query.isFetchNextPageError.value) {
			query.fetchNextPage();
		} else if (!query.isPending.value) {
			props.store.focusFound = false;
		}
	}
);

// Another warehouse or Show disabled changes the rows under a row, and a new list starts at its top, so every row is
// closed. The rows come back from the cache when the user opens them again under filters seen before. Refresh
// (`store.refreshes`) forgets the cache, so it closes them too.
watch(
	() => [JSON.stringify(cleanFilters(filters.value)), props.store.refreshes],
	() => {
		generation++;
		changeFilter.value = "";
		flashed.value = "";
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
					alternatives_only: row.alternatives_only ? 1 : 0,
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

// The grid's hint on a part that is short when an alternative has stock. It opens the row, so it shows only on a row that
// can open.
const gridHint = (row) => (canOpen(row) ? rowHint(row) : null);
const gridHintTitle = (row) => {
	const { alternative } = gridHint(row);
	return __("{0} has {1} available. Open to see it.", [alternative.item_code, numberText(alternative.available)]);
};

// The alternative row the user jumped to from a hint; it is highlighted.
const flashed = ref("");

async function showAlternative(entry) {
	const { alternative } = gridHint(entry.row);
	if (!open[entry.key]) await toggle(entry.row);
	const key = `alt:${entry.row.key}/${alternative.item_code}`;
	flashed.value = key;
	await nextTick();
	const at = entries.value.findIndex((one) => one.key === key);
	if (at >= 0) virtualizer.value.scrollToIndex(at, { align: "center" });
}

const totalWidth = computed(() => table.getTotalSize());

// A chip for each kind of change: `+3 added`, counted in all pages. A click shows only that kind, a second click all again.
const chips = computed(() => {
	const labels = { added: __("added"), removed: __("removed"), changed: __("changed") };
	return changeChips(pages.value[0]?.changes).map((chip) => ({ ...chip, text: `${chip.sign}${chip.count} ${labels[chip.kind]}` }));
});

function toggleChange(kind) {
	changeFilter.value = changeFilter.value === kind ? "" : kind;
	scrollToTop();
}

// The line above the grid says only what the user needs: what a compare shows, and that a compare still needs a BOM.
const statusText = computed(() => {
	const { bom, compare_with } = props.store.filters;
	if (comparing.value) return pages.value.length ? __("What changed from {0} to {1}", [compare_with, bom]) : "";
	// Compare with needs a BOM; without one the grid lists the Items as usual.
	return compare_with && !bom ? __("Choose a BOM to compare {0} with.", [compare_with]) : "";
});

// The "Loading..." line above the grid. Not for the next page: the grid's own last row says that.
const busy = computed(() => showsBusyLine(query.isFetching.value, query.isFetchingNextPage.value));

const moreText = computed(() =>
	query.isFetchNextPageError.value ? __("The next rows could not be loaded. Scroll or use Refresh to try again.") : __("Loading more...")
);

const emptyText = computed(() => {
	if (query.isFetching.value || entries.value.length) return "";
	if (query.isError.value) return __("The items could not be loaded. Use Refresh to try again.");
	if (query.isPending.value) return "";
	const clean = cleanFilters(filters.value);
	if (comparing.value) {
		return __("No line that passes the filters differs between {0} and {1}.", [clean.bom, clean.compare_with]);
	}
	const named = clean.bom ? [] : lineOnlyLabels(clean.columns, props.columns);
	if (named.length) {
		return __("Choose a BOM to use the {0} filter.", [named.join(", ")]);
	}
	return __("No items match.");
});

const sortMark = (state) => (state === "asc" ? "↑" : state === "desc" ? "↓" : "");
const ariaSort = (state) => (state === "asc" ? "ascending" : state === "desc" ? "descending" : undefined);
const ariaExpanded = (entry) => (entry && entry.row && canOpen(entry.row) ? !!open[entry.key] : undefined);
const indent = (depth) => depth * INDENT_PX + 22;
const docLink = (doctype, name) => `/app/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}`;
const itemLink = (code) => docLink("Item", code);

function cellText(cell) {
	const { fieldtype, currency } = cell.column.columnDef.meta;
	return formatCell(cell.getValue(), fieldtype, currency);
}

function formatCell(value, fieldtype, currency = "") {
	if (value === null || value === undefined || value === "") return "";
	if (fieldtype === "Currency") return format_currency(value, currency || undefined);
	if (fieldtype === "Check") return value ? "✓" : "";
	if (["Float", "Int", "Percent"].includes(fieldtype)) return numberText(value);
	return value;
}

// The cell's value in the older BOM, for a changed line.
function previousText(cell, row) {
	const { fieldtype, currency } = cell.column.columnDef.meta;
	const text = formatCell(row.previous[cell.column.id], fieldtype, currency);
	return text || "–";
}

// `+ added`, `− removed`, `~ changed`: what the Change column says about a line. Blank for a line that did not change.
function changeLabel(row) {
	const found = CHANGES.find((change) => change.kind === row.change);
	if (!found) return "";
	return `${found.sign} ${{ added: __("added"), removed: __("removed"), changed: __("changed") }[found.kind]}`;
}

// Hovering the Change cell of a changed line lists every field that changed, also the ones with no column.
function changeTitle(row) {
	return changedFields(row).map(fieldLabel).join(", ");
}

// A column's label, else the label BOM Item gives the field.
function fieldLabel(fieldname) {
	const column = props.columns.find((c) => c.id === fieldname);
	return column ? column.header : __(frappe.meta.get_label("BOM Item", fieldname));
}

// Short stock is red.
function valueClass(cell, row) {
	const id = cell.column.id;
	return { "pe-short": (id === "back_order" && row.back_order > 0) || (id === "available" && row.available < 0) };
}

function rowClass(entry) {
	if (!entry) return "pe-loader";
	return {
		"pe-child": entry.depth > 0,
		[`pe-${entry.row?.change}`]: !!entry.row?.change,
		"pe-drawn": !!entry.row && drawnBomItems.value.has(entry.row.bom_item),
		"pe-flash": entry.key === flashed.value,
	};
}

function cellClass(cell, row) {
	const id = cell.column.id;
	return {
		"pe-num": cell.column.columnDef.meta.numeric,
		"pe-edited": isEdited(row, id),
		"pe-struck": isStruck(row, id),
	};
}

defineExpose({ query });
</script>

<style>
/* A part in the Picked tray's sheet, and the sheet's heading: code, name, qty, UOM, Available. Under them, the stock hint
   and the picker's quote. */
.pe-part {
	display: grid;
	grid-template-columns: 200px minmax(0, 1fr) 90px 60px 90px;
	gap: var(--margin-sm);
	align-items: center;
	min-height: 28px;
}
.pe-part-code,
.pe-part-name {
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.pe-part-num {
	text-align: right;
	font-variant-numeric: tabular-nums;
}
.pe-part-quote {
	font-size: var(--text-xs);
	color: var(--text-on-orange);
}
.pe-part-quote.pe-covered {
	color: var(--text-on-green);
}
.pe-part-qty {
	text-align: right;
}
.pe-part-qty.invalid {
	border-color: var(--red-500);
}
.pe-hint {
	display: flex;
	align-items: center;
	gap: var(--margin-sm);
	margin: 4px 0;
	padding: 4px var(--padding-sm);
	border-radius: var(--border-radius, 6px);
	font-size: var(--text-xs);
}
.pe-hint-text {
	flex: 1;
}
.pe-hint-yellow {
	background: var(--bg-yellow);
	color: var(--text-on-yellow);
}
.pe-hint-red {
	background: var(--bg-red);
	color: var(--text-on-red);
}
.pe-hint-green {
	background: var(--bg-green);
	color: var(--text-on-green);
	justify-content: space-between;
}
.pe-alt-hint {
	border: 0;
	cursor: pointer;
}
/* The alternative row a hint jumped to. */
.pe-tr.pe-flash {
	background: var(--bg-yellow);
	box-shadow: inset 3px 0 0 var(--yellow-500, currentColor);
}
.pe-make {
	position: relative;
}
.pe-make-menu {
	display: block;
	top: auto;
	bottom: 100%;
	right: 0;
	left: auto;
}
.pe-files {
	display: flex;
	align-items: center;
	gap: 4px;
}
.pe-file {
	display: inline-flex;
	flex: none;
	text-decoration: none;
}
.pe-thumb {
	width: 24px;
	height: 24px;
	object-fit: cover;
	border: 1px solid var(--border-color);
	border-radius: 4px;
}
.pe-file-icon {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	min-width: 24px;
	height: 24px;
	padding: 0 3px;
	font-size: 9px;
	font-weight: var(--weight-bold);
	color: var(--text-muted);
	background: var(--control-bg);
	border: 1px solid var(--border-color);
	border-radius: 4px;
}
.pe-more {
	flex: none;
	padding: 0 2px;
	border: 0;
	background: transparent;
	font-size: var(--text-xs);
	color: var(--text-muted);
	cursor: pointer;
}
.pe-more:hover {
	color: var(--text-color);
	text-decoration: underline;
}
.pe-child {
	background: var(--subtle-accent);
}
/* The row of the callout picked on the Drawing pane. */
.pe-tr.pe-drawn {
	background: var(--bg-blue);
	box-shadow: inset 3px 0 0 var(--primary);
}
/* The page: the grid, and the Drawing pane beside it when a drawing is chosen. Its sides are padded by `hub-page`
   (public/css/hub_page.css). */
.item-explorer-split {
	display: flex;
	align-items: flex-start;
	gap: var(--margin-md);
}
.item-explorer-split > .item-explorer {
	flex: 1;
	min-width: 0;
}
.item-explorer-drawing {
	flex: 0 0 min(58%, 880px);
	min-width: 0;
}
/* In the item picker's dialog the grid and the drawing are as tall as the dialog allows, not the page. */
.ip-dialog .pe-scroll {
	height: max(200px, calc(min(52vh, 480px) - var(--pe-tray-space, 0px)));
	min-height: 0;
}
.ip-dialog .modal-dialog {
	max-width: min(1500px, 96vw);
}
.ip-dialog .item-explorer-drawing {
	flex-basis: 46%;
}
.ip-dialog .item-explorer-drawing .ev-viewer {
	--ev-height: min(52vh, 480px);
	grid-template-columns: minmax(0, 1fr) 220px;
}
.ip-totals {
	margin-top: var(--margin-sm);
	font-weight: var(--weight-bold);
}
.item-explorer-drawing[hidden] {
	display: none;
}
.item-explorer-drawing .ev-viewer {
	--ev-height: max(520px, calc(100dvh - 235px));
	grid-template-columns: minmax(0, 1fr) 280px;
}
.ie-drawing-head {
	display: flex;
	align-items: center;
	gap: var(--margin-sm);
	margin-bottom: var(--margin-sm);
}
.ie-drawing-head strong {
	flex: 1;
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.ie-drawing-note {
	min-height: 2.6em;
	margin-bottom: var(--margin-sm);
	font-size: var(--text-sm);
}
@media (max-width: 1100px) {
	.item-explorer-split {
		flex-direction: column;
	}
	.item-explorer-split > .item-explorer,
	.item-explorer-drawing {
		flex: none;
		width: 100%;
	}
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
.pe-drawing {
	flex: none;
	margin-left: 4px;
	padding: 1px 5px;
	line-height: 1;
}
.pe-short {
	color: var(--red-500);
}
.pe-compare {
	display: flex;
	flex-direction: column;
	gap: var(--margin-sm);
}
.pe-chips {
	display: flex;
	gap: var(--margin-sm);
}
.pe-chip {
	border: 1px solid transparent;
}
.pe-chip-green {
	background: var(--bg-green);
	color: var(--text-on-green);
}
.pe-chip-red {
	background: var(--bg-red);
	color: var(--text-on-red);
}
.pe-chip-yellow {
	background: var(--bg-yellow);
	color: var(--text-on-yellow);
}
.pe-chip.active {
	border-color: currentColor;
	font-weight: var(--weight-bold);
}
.pe-header-diff table {
	width: auto;
	margin: var(--margin-sm) 0 0;
}
.pe-added {
	background: var(--bg-green);
}
.pe-removed {
	background: var(--bg-red);
}
.pe-edited {
	background: var(--bg-yellow);
}
.pe-struck,
.pe-was {
	text-decoration: line-through;
	color: var(--text-muted);
}
.pe-edit {
	white-space: nowrap;
}
</style>
