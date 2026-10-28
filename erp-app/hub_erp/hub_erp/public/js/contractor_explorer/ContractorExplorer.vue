<template>
	<div class="pe ce">
		<div class="pe-main">
			<div v-if="statusText || busy || trayHidden" class="pe-status text-muted">
				<span>{{ statusText }}</span>
				<span v-if="busy" class="pe-busy">{{ __("Loading...") }}</span>
				<button v-if="trayHidden" class="btn btn-default btn-xs pe-tray-show" @click="store.trayHidden = false">
					{{ __("Picked ({0})", [store.picks.size]) }}
				</button>
			</div>
			<div ref="scroller" class="pe-scroll">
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
							:class="{ 'ce-picked': tableRows[item.index] && tableRows[item.index].getIsSelected() }"
							:style="{ transform: `translateY(${item.start}px)`, height: item.size + 'px' }"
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
										{{ __("dealer's #{0}", [cell.getValue()]) }}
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
				<div v-if="emptyText" class="pe-empty text-muted">{{ emptyText }}</div>
			</div>
		</div>
		<PickedTray v-if="pickable && store.picks.size && !store.trayHidden" :store="store" :label="__('Picked contractor')">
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
import { computed, reactive, ref, watch } from "vue";
import { useInfiniteQuery } from "@tanstack/vue-query";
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
import PickedTray from "../explorer_grid/PickedTray.vue";
import { FILTER_DELAY_MS, cleanTexts, debounce } from "../explorer_grid/column_filters.js";
import { needsNextPage, nextPageParam, showsBusyLine } from "../explorer_grid/paging.js";
import { applySelection, selectionOf } from "../explorer_grid/picks.js";
import { MIN_COLUMN_WIDTH } from "../explorer_grid/columns.js";
import { pageKey } from "./grid_keys.js";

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
const API = "hub_erp.service.contractors.api";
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

const features = tableFeatures({ rowSortingFeature, rowSelectionFeature, columnSizingFeature, columnResizingFeature });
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
	...props.columns.map((column) => ({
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
const sendTexts = debounce(() => {
	props.store.columnFilters = cleanTexts(typed);
}, FILTER_DELAY_MS);
const filters = computed(() => ({ ...props.store.filters, columns: props.store.columnFilters }));

function typeIn(column, text) {
	typed[column] = text;
	sendTexts();
}

// The server ranks the contractors; a click on a heading sorts by that column instead.
const sorting = ref([]);

const query = useInfiniteQuery({
	queryKey: computed(() => pageKey(filters.value, sorting.value, props.store.pageSize)),
	initialPageParam: 0,
	queryFn: ({ queryKey, pageParam }) => {
		const [, chosen, sort, pageSize] = queryKey;
		return frappe.xcall(`${API}.find_contractors`, { filters: chosen, start: pageParam, page_length: pageSize, ...sort });
	},
	getNextPageParam: nextPageParam,
	staleTime: FRESH_MS,
	// While other filters load, the rows on screen stay.
	placeholderData: (previous) => previous,
});

const pages = computed(() => query.data.value?.pages || []);
const entries = computed(() => pages.value.flatMap((page) => page.rows).map((row) => ({ key: row.key, row, parent: null })));
const selection = computed(() => selectionOf(props.store.picks, entries.value, CONTRACTOR.keyOf));
const trayHidden = computed(() => props.pickable && props.store.picks.size > 0 && props.store.trayHidden);
watch(
	() => props.store.picks.size,
	(size, before) => {
		if (size > before) props.store.trayHidden = false;
	}
);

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
		sorting.value = typeof update === "function" ? update(sorting.value) : update;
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

const lastDrawn = computed(() => {
	const drawn = virtualizer.value.getVirtualItems();
	return drawn.length ? drawn[drawn.length - 1].index : -1;
});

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

watch(() => JSON.stringify(filters.value), scrollToTop);

watch(
	() => pages.value[0]?.max_page_length,
	(limit) => {
		if (limit) props.store.maxPageLength = limit;
	},
	{ immediate: true }
);

const totalWidth = computed(() => table.getTotalSize());

// The line above the grid: what the ranking counted, so the user knows why the order is what it is.
const statusText = computed(() => {
	const first = pages.value[0];
	if (!first) return "";
	const { postal_code, territory, item_code } = props.store.filters;
	const area = [postal_code, territory].filter(Boolean).join(", ");
	const parts = [];
	if (area) parts.push(__("area {0}", [area]));
	if (item_code) parts.push(__("model {0}", [item_code]));
	parts.push(__("estimate for {0} h", [first.hours]));
	return __("{0} contractors · ranked by {1}", [first.total, parts.join(" · ")]);
});

const busy = computed(() => showsBusyLine(query.isFetching.value, query.isFetchingNextPage.value));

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
/* In a dialog the grid is as tall as the dialog allows, not the page. */
.ce-dialog .pe-scroll {
	height: min(60vh, 560px);
}
.ce-dialog .pe-tray {
	max-height: min(60vh, 560px);
	min-height: 0;
	width: 280px;
}
</style>
