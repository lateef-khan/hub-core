<template>
	<section class="pe-tray" :aria-label="label">
		<div v-if="store.sheetOpen" class="pe-sheet" :style="{ height: store.sheetHeight + 'px' }">
			<div
				class="pe-sheet-handle"
				role="separator"
				aria-orientation="horizontal"
				:aria-label="__('Resize')"
				@pointerdown="startResize"
			></div>
			<div class="pe-sheet-list">
				<div v-if="$slots.head" class="pe-sheet-row pe-sheet-head">
					<div class="pe-sheet-body"><slot name="head" /></div>
					<span class="pe-sheet-remove"></span>
				</div>
				<div v-for="[key, pick] in list" :key="key" class="pe-sheet-row">
					<div class="pe-sheet-body">
						<slot :pick="pick" />
					</div>
					<button class="pe-sheet-remove" :title="__('Remove')" :aria-label="__('Remove {0}', [key])" @click="picks.delete(key)">
						&times;
					</button>
				</div>
			</div>
		</div>
		<div class="pe-bar">
			<b class="pe-bar-count">{{ __("{0} picked", [picks.size]) }}</b>
			<slot name="chips" :open="open" />
			<span class="pe-bar-gap"></span>
			<button class="btn btn-default btn-xs" @click="clear">{{ __("Clear") }}</button>
			<button class="btn btn-default btn-sm" :aria-expanded="store.sheetOpen" @click="store.sheetOpen = !store.sheetOpen">
				{{ store.sheetOpen ? __("Hide picks") : __("Show picks") }}
			</button>
			<slot name="actions" />
		</div>
	</section>
</template>

<script setup>
import { computed } from "vue";
import { sheetHeightAt } from "./picks.js";

// The Picked tray: a bar at the foot of the explorer, as wide as the grid, with the count and the actions, and over it,
// when the user opens it, a sheet that lists the picks in full. The grid keeps its whole width. `store` is the
// explorer's: the picks (a Map, see picks.js), whether the sheet is open and its height. Each explorer draws a pick in
// the default slot (`pick`) and may give the sheet a heading (`head`), the bar its warnings (`chips`, with `open`, which
// opens the sheet) and its buttons (`actions`); the tray adds the Remove button beside each pick.
const props = defineProps({
	store: { type: Object, required: true },
	// What a screen reader calls the tray: "Picked items", "Picked contractor".
	label: { type: String, required: true },
});

const __ = window.__;
const picks = computed(() => props.store.picks);
const list = computed(() => [...picks.value.entries()]);

function clear() {
	picks.value.clear();
}

function open() {
	props.store.sheetOpen = true;
}

// Dragging the handle up makes the sheet taller, and the grid shorter by as much.
function startResize(event) {
	const handle = event.currentTarget;
	const startY = event.clientY;
	const startHeight = props.store.sheetHeight;
	handle.setPointerCapture(event.pointerId);
	const move = (moved) => {
		props.store.sheetHeight = sheetHeightAt(startHeight + startY - moved.clientY, window.innerHeight);
	};
	const stop = () => {
		handle.removeEventListener("pointermove", move);
		handle.removeEventListener("pointerup", stop);
		handle.removeEventListener("pointercancel", stop);
	};
	handle.addEventListener("pointermove", move);
	handle.addEventListener("pointerup", stop);
	handle.addEventListener("pointercancel", stop);
}
</script>

<style>
.pe-tray {
	flex: none;
	display: flex;
	flex-direction: column;
	background: var(--fg-color);
	border: 1px solid var(--border-color);
	border-radius: var(--radius);
	font-size: var(--text-sm);
	color: var(--text-color);
}
.pe-sheet {
	display: flex;
	flex-direction: column;
	min-height: 0;
	border-bottom: 1px solid var(--border-color);
}
.pe-sheet-handle {
	flex: none;
	height: 10px;
	cursor: ns-resize;
	touch-action: none;
	display: flex;
	align-items: center;
	justify-content: center;
}
.pe-sheet-handle::after {
	content: "";
	width: 36px;
	height: 3px;
	border-radius: 3px;
	background: var(--gray-400, var(--border-color));
}
.pe-sheet-list {
	flex: 1;
	overflow-y: auto;
	padding: 0 var(--padding-md) var(--padding-sm);
}
.pe-sheet-row {
	display: flex;
	align-items: flex-start;
	gap: var(--margin-sm);
	padding: var(--padding-xs, 4px) 0;
	border-bottom: 1px solid var(--border-color);
}
.pe-sheet-head {
	position: sticky;
	top: 0;
	z-index: 1;
	background: var(--fg-color);
	color: var(--text-muted);
	font-size: var(--text-xs);
}
.pe-sheet-body {
	flex: 1;
	min-width: 0;
}
/* Level with the first line of a pick, above its hint. */
.pe-sheet-remove {
	flex: none;
	width: 20px;
	height: 28px;
	border: 0;
	background: none;
	color: var(--text-muted);
	cursor: pointer;
}
button.pe-sheet-remove:hover {
	color: var(--red-500);
}
.pe-bar {
	display: flex;
	align-items: center;
	gap: var(--margin-sm);
	padding: var(--padding-sm) var(--padding-md);
}
.pe-bar-count {
	white-space: nowrap;
}
.pe-bar-gap {
	flex: 1;
}
/* A warning of the bar: a click opens the sheet. */
.pe-bar-chip {
	border: 0;
	border-radius: 999px;
	padding: 1px 8px;
	font-size: var(--text-xs);
	cursor: pointer;
	white-space: nowrap;
}
.pe-bar-chip-yellow {
	background: var(--bg-yellow);
	color: var(--text-on-yellow);
}
.pe-bar-chip-red {
	background: var(--bg-red);
	color: var(--text-on-red);
}
</style>
