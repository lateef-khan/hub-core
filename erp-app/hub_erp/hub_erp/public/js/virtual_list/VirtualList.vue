<!-- License: MIT -->
<!-- The scrolling part of a list that loads more as the user scrolls, shared by the Item Explorer and Contractor Explorer grids
(Desk bundles) and the Field Service lists (the framework's UI kit pages), so it must not use anything of Desk or the framework's UI kit. It draws only the
rows on screen (TanStack Virtual), tells the caller to load the next page before the user reaches the end (`more`, see paging.js),
keeps one more row at the end of the list while there is a next page (the loading row), and shows the `empty` slot when there is
nothing to list. The caller draws everything else: a row, the loading row, the heading of a grid. -->
<template>
	<div ref="root">
		<slot :rows="rows" :totalSize="totalSize" :measure="measure" />
		<slot v-if="!items.length && !busy" name="empty" />
	</div>
</template>

<script setup>
import { useVirtualizer, useWindowVirtualizer } from "@tanstack/vue-virtual";
import { computed, nextTick, onMounted, ref, watch } from "vue";

import { LOOKAHEAD_ROWS, needsNextPage } from "./paging.js";
import { scrollParent } from "./scroll_parent.js";

const props = defineProps({
	// The rows loaded so far, in order.
	items: { type: Array, required: true },
	// A row's key: stays the same when rows are added before it.
	itemKey: { type: Function, required: true },
	// A row's height in pixels: a guess until the row is drawn when the caller passes `measure` as the ref of each row (with its
	// `data-index`), otherwise its real height.
	rowHeight: { type: Number, required: true },
	// Pixels between two rows (rows of a measured list that are not spaced with their own margin).
	gap: { type: Number, default: 0 },
	// How many rows past the edge of the screen are drawn.
	overscan: { type: Number, default: 12 },
	// "self": the list's own element scrolls, and the caller gives it a height and `overflow: auto`. "ancestor": the list is
	// part of a page, and the nearest element above it that scrolls up and down (a shell of the page) is what scrolls.
	// "window": the list is part of a web page that scrolls as a whole (the shop); the browser window is what scrolls. Chosen
	// when the list is made: a list does not change mode.
	scroll: { type: String, default: "self", validator: (value) => ["self", "ancestor", "window"].includes(value) },
	// How many rows before the last loaded row the next page is asked for: more for short rows, fewer for tall ones.
	lookahead: { type: Number, default: LOOKAHEAD_ROWS },
	// There is a next page to ask for.
	hasMore: { type: Boolean, default: false },
	// A call for rows is on its way.
	busy: { type: Boolean, default: false },
	// The last call for the next page failed: it is asked again only after the user scrolls.
	failed: { type: Boolean, default: false },
});
const emit = defineEmits(["more", "top"]);

const LOADING_ROW = "loading-row";

const root = ref(null);
const scroller = ref(null);
// Where the list starts in the scrolling element, when that is not the list itself.
const margin = ref(0);

const inWindow = props.scroll === "window";

function findScroller() {
	if (props.scroll === "self") return root.value;
	if (inWindow) return window;

	// With no scrolling element above, the list is as tall as its rows and draws all of them.
	return scrollParent(root.value) || root.value;
}

function readMargin() {
	const element = scroller.value;
	if (inWindow) margin.value = root.value.getBoundingClientRect().top + window.scrollY;
	else margin.value = element && element !== root.value ? root.value.getBoundingClientRect().top - element.getBoundingClientRect().top + element.scrollTop : 0;
}

// Before useVirtualizer's own onMounted, which needs the element.
onMounted(() => {
	scroller.value = findScroller();
	readMargin();
});

const options = computed(() => {
	const element = scroller.value;

	return {
		count: props.items.length + (props.hasMore ? 1 : 0),
		getScrollElement: () => element,
		estimateSize: () => props.rowHeight,
		getItemKey: (index) => (index < props.items.length ? props.itemKey(props.items[index]) : LOADING_ROW),
		overscan: props.overscan,
		gap: props.gap,
		scrollMargin: margin.value,
	};
});
const virtualizer = inWindow ? useWindowVirtualizer(options) : useVirtualizer(options);

// What the caller draws: `item` is the row's data, null for the loading row; `start` is the pixels from the top of the list.
const rows = computed(() =>
	virtualizer.value.getVirtualItems().map((one) => ({
		key: one.key,
		index: one.index,
		start: one.start - margin.value,
		size: one.size,
		item: props.items[one.index] ?? null,
	}))
);
const totalSize = computed(() => virtualizer.value.getTotalSize());
const measure = (element) => (element ? virtualizer.value.measureElement(element) : undefined);

// The index of the last row drawn. It changes when the user scrolls, and when rows arrive.
const lastDrawn = computed(() => {
	const drawn = virtualizer.value.getVirtualItems();

	return drawn.length ? drawn[drawn.length - 1].index : -1;
});

// The index of the first row that reaches into the screen: the row at the top, whatever is drawn above it. The caller hears of
// a change (`top`), for example to write the place in the page address.
const firstVisible = computed(() => {
	const offset = virtualizer.value.scrollOffset ?? 0;
	const row = virtualizer.value.getVirtualItems().find((one) => one.end > offset);

	return row ? row.index : 0;
});
watch(firstVisible, (index) => emit("top", index));

// Ask for the next page when the drawn rows reach the end of what is loaded. Also when the rows do not fill the screen
// yet, or a page just arrived and the user is still at the end.
watch(
	() => [lastDrawn.value, props.items.length, props.hasMore, props.busy],
	([drawn], previous) => {
		const wanted = needsNextPage({
			lastDrawn: drawn,
			rowCount: props.items.length,
			hasNextPage: props.hasMore,
			busy: props.busy,
			failed: props.failed,
			lookahead: props.lookahead,
			scrolled: !previous || drawn !== previous[0],
		});
		if (wanted) emit("more");
	}
);

// Rows above the list can change its place.
watch(
	() => props.items.length,
	() => nextTick(readMargin)
);

defineExpose({
	scrollToIndex: (index, options) => virtualizer.value.scrollToIndex(index, options),
	scrollToTop() {
		if (inWindow) window.scrollTo(0, margin.value);
		else if (scroller.value) scroller.value.scrollTop = margin.value;
	},
});
</script>
