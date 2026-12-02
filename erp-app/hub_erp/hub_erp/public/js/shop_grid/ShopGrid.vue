<!-- License: MIT -->
<!-- The shop's product list as one scrolling list (the virtual list of virtual_list/ in its "window" mode, because a shop page scrolls
as a whole). The shop script (shop_finished_good_filter.js) mounts it in Webshop's grid area with the first page Webshop's own call
answered; it asks for the next pages itself. It draws only the rows on screen, each part with Webshop's own card markup (`render`), the
parts a row holds by the width of the screen (3, 2 on a phone, 1 in the list view). Under the grid are real links to the pages
before and after, so a visitor or a crawler that does not scroll can still reach every part. It says which page the top of the list is on
(`start`) so the page address can follow, and keeps its parts and place for the visit back from a part's page.
Everything it says comes in `labels`, so the strings stay in the shop script, where the framework finds them for translation. -->
<template>
	<div class="shop-grid" :class="`shop-grid-${view}`" :style="{ '--shop-grid-cols': cols }">
		<div v-if="countText" class="shop-grid-count" role="status">{{ countText }}</div>
		<a v-if="listStart > 0" class="shop-grid-previous" :href="hrefFor(Math.max(0, listStart - pageLength))">{{ labels.previous }}</a>
		<VirtualList
			ref="list"
			scroll="window"
			:items="rows"
			:item-key="rowKey"
			:row-height="estimate"
			:overscan="OVERSCAN"
			:lookahead="LOOKAHEAD"
			:has-more="hasMore"
			:busy="busy"
			:failed="failed"
			@more="more"
			@top="trackTop"
		>
			<template #default="{ rows: drawn, totalSize, measure }">
				<div class="shop-grid-body" :style="{ height: `${totalSize}px` }">
					<div v-for="row in drawn" :key="row.key" :ref="measure" class="shop-grid-row" :data-index="row.index" :style="{ transform: `translateY(${row.start}px)` }">
						<div v-if="row.item" class="shop-grid-cells" v-html="cellsOf(row.item)"></div>
						<div v-else-if="failed" class="shop-grid-failed" role="alert">
							{{ labels.failed }}
							<button type="button" class="btn btn-default btn-sm" @click="retry">{{ labels.retry }}</button>
						</div>
						<div v-else class="shop-grid-loading" aria-hidden="true">
							<div v-for="n in cols" :key="n" class="shop-grid-skeleton"></div>
						</div>
					</div>
				</div>
			</template>
		</VirtualList>
		<nav v-if="topStart > 0 || nextStart_ !== null" class="shop-grid-pages" :aria-label="labels.pages">
			<a v-if="topStart > 0" rel="prev" :href="hrefFor(previousStart)">{{ labels.previous }}</a>
			<a v-if="nextStart_ !== null" rel="next" :href="hrefFor(nextStart_)">{{ labels.next }}</a>
		</nav>
	</div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue";

import VirtualList from "../virtual_list/VirtualList.vue";

const props = defineProps({
	// The page the address names: `items` (Webshop's first answer), the `start` it was asked for, the page length and the
	// parts the whole search has (`total`, null when the server does not say).
	first: { type: Object, required: true },
	// Asks the server for the page at `start`: resolves to `{ items, total }`, rejects when the call fails.
	fetchPage: { type: Function, required: true },
	// One part's markup: Webshop's card (view "grid") or list row (view "list").
	render: { type: Function, required: true },
	view: { type: String, default: "grid", validator: (value) => ["grid", "list"].includes(value) },
	// What the list says: `count(total)`, `failed`, `retry`, `previous`, `next`, `pages`.
	labels: { type: Object, required: true },
	// The address of the page that starts at `start`.
	hrefFor: { type: Function, required: true },
	// Where the loaded parts and the place are kept for the way back (sessionStorage), under `storageKey()`.
	storage: { type: Object, default: () => window.sessionStorage },
	storageKey: { type: Function, required: true },
	// A first guess of a row's height in pixels, until the list has drawn the rows and measured them.
	rowHeight: { type: Number, default: 0 },
	// The visitor came back to this address (back or reload): take the parts and the place that were kept.
	restore: { type: Boolean, default: false },
});
const emit = defineEmits(["start"]);

// Cards are tall: a few rows past the screen, and the next page asked for while the visitor is a few rows from the end.
const OVERSCAN = 3;
const LOOKAHEAD = 4;
const GRID_ROW_ESTIMATE = 400;
const LIST_ROW_ESTIMATE = 160;

const list = ref(null);
const kept = props.restore ? readKept() : null;

const items = shallowRef(kept ? kept.items : [...props.first.items]);
const listStart = kept ? kept.listStart : props.first.start;
const nextStart = ref(kept ? kept.nextStart : props.first.start + props.first.pageLength);
const total = ref(kept ? kept.total : props.first.total);
const lastPageFull = ref(items.value.length >= props.first.pageLength);
const exhausted = ref(false);
const busy = ref(false);
const failed = ref(false);
const phone = ref(false);
const topStart = ref(props.first.start);
const rowSize = ref(kept && kept.rowSize ? kept.rowSize : 0);
// The row at the top of the screen, for the visit back.
let topRow = 0;
let unmounted = false;

const pageLength = props.first.pageLength;
const cols = computed(() => {
	if (props.view === "list") return 1;
	return phone.value ? 2 : 3;
});
const estimate = computed(() => rowSize.value || props.rowHeight || (props.view === "list" ? LIST_ROW_ESTIMATE : GRID_ROW_ESTIMATE));
const hasMore = computed(() => !exhausted.value && (total.value != null ? nextStart.value < total.value : lastPageFull.value));
const countText = computed(() => (total.value == null ? "" : props.labels.count(total.value)));
const previousStart = computed(() => Math.max(0, topStart.value - pageLength));
// The page after the one at the top of the list, when the search has one.
const nextStart_ = computed(() => (total.value != null && topStart.value + pageLength < total.value ? topStart.value + pageLength : null));

const rows = computed(() => {
	const size = cols.value;
	const out = [];
	for (let at = 0; at < items.value.length; at += size) out.push(items.value.slice(at, at + size));

	return out;
});
const rowKey = (row) => `${props.view}${cols.value}:${keyOf(row[0])}`;
const keyOf = (item) => item.name || item.item_code;

// A part's markup is made once; it is made again when the view changes or a part changes.
let markup = new WeakMap();
watch(
	() => [props.view, props.render],
	() => {
		markup = new WeakMap();
	}
);
function htmlOf(item) {
	let html = markup.get(item);
	if (html === undefined) {
		html = props.render(item, props.view);
		markup.set(item, html);
	}

	return html;
}
const cellsOf = (row) => row.map(htmlOf).join("");

async function more() {
	if (busy.value || exhausted.value) return;

	busy.value = true;
	failed.value = false;
	const at = nextStart.value;
	try {
		const page = await props.fetchPage(at);
		if (unmounted) return;

		const seen = new Set(items.value.map(keyOf));
		items.value = items.value.concat(page.items.filter((item) => !seen.has(keyOf(item))));
		nextStart.value = at + pageLength;
		lastPageFull.value = page.items.length >= pageLength;
		if (page.total != null) total.value = page.total;
		if (!page.items.length) exhausted.value = true;
	} catch {
		if (!unmounted) failed.value = true;
	} finally {
		busy.value = false;
	}
}

// The user pressed "Try again".
function retry() {
	failed.value = false;
	more();
}

// --- The address follows the page under the top of the list ---------------------------------------------------------
function trackTop(index) {
	topRow = index;
	const start = listStart + Math.floor((index * cols.value) / pageLength) * pageLength;
	if (start === topStart.value) return;

	topStart.value = start;
	emit("start", start);
}

// --- The way back ---------------------------------------------------------------------------------------------------
function readKept() {
	try {
		return JSON.parse(props.storage.getItem(props.storageKey()));
	} catch (error) {
		return null;
	}
}

// The place is kept as the part at the top of the screen and how far it is scrolled off, not as pixels: the rows the user did not
// scroll past have only a guessed height, so the same pixels can hold other parts when the page is drawn again.
function keep() {
	const drawn = [...(list.value?.$el.querySelectorAll("[data-index]") || [])];
	const heights = drawn.map((row) => row.getBoundingClientRect().height).filter(Boolean);
	const size = heights.length ? Math.round(heights.reduce((sum, height) => sum + height, 0) / heights.length) : 0;
	const top = drawn.find((row) => Number(row.dataset.index) === topRow);
	try {
		props.storage.setItem(
			props.storageKey(),
			JSON.stringify({
				listStart,
				items: items.value,
				nextStart: nextStart.value,
				total: total.value,
				anchor: { item: topRow * cols.value, offset: top ? Math.max(0, Math.round(-top.getBoundingClientRect().top)) : 0 },
				rowSize: size || rowSize.value,
			})
		);
	} catch (error) {
		// A full storage only means the visit back starts at the top.
	}
}

// Nothing is drawn yet, so every row has the guessed height (the average the list measured before it was left): the row of the
// part is that many rows down the list, and the user is scrolled the same way into it.
function putBack({ item, offset }) {
	const listTop = list.value.$el.getBoundingClientRect().top + window.scrollY;
	window.scrollTo(0, listTop + Math.floor(item / cols.value) * estimate.value + offset);
}

// --- A part changed on the page (in the cart, on the wish list) -----------------------------------------------------
function patchItem(code, changes) {
	items.value = items.value.map((item) => (item.item_code === code ? { ...item, ...changes } : item));
}

onMounted(() => {
	const query = window.matchMedia("(max-width: 575.98px)");
	const narrow = (event) => (phone.value = event.matches);
	phone.value = query.matches;
	query.addEventListener("change", narrow);
	window.addEventListener("pagehide", keep);
	cleanup = () => {
		query.removeEventListener("change", narrow);
		window.removeEventListener("pagehide", keep);
	};
	if (kept && kept.anchor) nextTick(() => putBack(kept.anchor));
});

let cleanup = () => {};
onBeforeUnmount(() => {
	unmounted = true;
	cleanup();
});

defineExpose({ patchItem, loadedCount: computed(() => items.value.length) });
</script>
