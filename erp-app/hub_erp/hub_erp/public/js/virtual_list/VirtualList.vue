<!-- License: MIT -->
<!-- The scrolling part of a list that loads more as the user scrolls, shared by the Item Explorer and Contractor Explorer grids
(Desk bundles) and the Field Service lists (frappe-ui pages), so it must not use anything of Desk or frappe-ui. It draws only the
rows on screen (TanStack Virtual), tells the caller to load the next page before the user reaches the end (`more`, see paging.js),
keeps one more row at the end of the list while there is a next page (the loading row), and shows the `empty` slot when there is
nothing to list. The caller draws everything else: a row, the loading row, the heading of a grid. -->
<template>
	<div ref="root">
		<slot :rows="rows" :totalSize="totalSize" :measure="measure" :failed="failed" />
		<slot v-if="!items.length && !busy" name="empty" />
	</div>
</template>

<script setup>
import { useVirtualizer } from "@tanstack/vue-virtual";
import { computed, nextTick, onMounted, ref, watch } from "vue";

import { needsNextPage } from "./paging.js";
import { scrollParent } from "./scroll_parent.js";

const props = defineProps({
	// The rows loaded so far, in order.
	items: { type: Array, required: true },
	// A row's key: stays the same when rows are added before it.
	itemKey: { type: Function, required: true },
	// A row's height in pixels: its real height when `measured` is false, otherwise a guess until the row is drawn.
	rowHeight: { type: Number, required: true },
	// Rows of other heights (call `measure` as the ref of each row, with its `data-index`).
	measured: { type: Boolean, default: false },
	// Pixels between two rows (rows of a measured list that are not spaced with their own margin).
	gap: { type: Number, default: 0 },
	// How many rows past the edge of the screen are drawn.
	overscan: { type: Number, default: 12 },
	// "self": the list's own element scrolls, and the caller gives it a height and `overflow: auto`. "ancestor": the list is
	// part of a page, and the nearest element above it that scrolls up and down (a shell of the page) is what scrolls.
	scroll: { type: String, default: "self", validator: (value) => ["self", "ancestor"].includes(value) },
	// There is a next page to ask for.
	hasMore: { type: Boolean, default: false },
	// A call for rows is on its way.
	busy: { type: Boolean, default: false },
	// The last call for the next page failed: it is asked again only after the user scrolls.
	failed: { type: Boolean, default: false },
});
const emit = defineEmits(["more"]);

const LOADING_ROW = "loading-row";

const root = ref(null);
const scroller = ref(null);
// Where the list starts in the scrolling element, when that is not the list itself.
const margin = ref(0);

function findScroller() {
	if (props.scroll === "self") return root.value;

	// With no scrolling element above, the list is as tall as its rows and draws all of them.
	return scrollParent(root.value) || root.value;
}

function readMargin() {
	const element = scroller.value;
	margin.value = element && element !== root.value ? root.value.getBoundingClientRect().top - element.getBoundingClientRect().top + element.scrollTop : 0;
}

// Before useVirtualizer's own onMounted, which needs the element.
onMounted(() => {
	scroller.value = findScroller();
	readMargin();
});

const virtualizer = useVirtualizer(
	computed(() => {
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
	})
);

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
		if (scroller.value) scroller.value.scrollTop = margin.value;
	},
});
</script>
