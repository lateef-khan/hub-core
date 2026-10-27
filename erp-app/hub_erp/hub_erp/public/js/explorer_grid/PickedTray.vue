<template>
	<aside class="pe-tray" :aria-label="label">
		<div class="pe-tray-head">
			<span class="pe-tray-title">{{ __("Picked ({0})", [picks.size]) }}</span>
			<button class="btn btn-default btn-xs" @click="clear">{{ __("Clear") }}</button>
			<button class="btn btn-default btn-xs" :title="__('Hide')" :aria-label="__('Hide')" @click="store.trayHidden = true">
				&times;
			</button>
		</div>
		<div class="pe-tray-list">
			<div v-for="[key, pick] in list" :key="key" class="pe-tray-row">
				<div class="pe-tray-body">
					<slot :pick="pick" />
				</div>
				<button class="pe-tray-remove" :title="__('Remove')" :aria-label="__('Remove {0}', [key])" @click="picks.delete(key)">
					&times;
				</button>
			</div>
		</div>
	</aside>
</template>

<script setup>
import { computed } from "vue";

// `store` is the explorer's: the picks (a Map, see picks.js) and whether the user hid the tray. Each explorer draws a
// pick in the default slot (`pick`); the tray adds the Remove button beside it.
const props = defineProps({
	store: { type: Object, required: true },
	// What a screen reader calls the tray: "Picked parts", "Picked contractor".
	label: { type: String, required: true },
});

const __ = window.__;
const picks = computed(() => props.store.picks);
const list = computed(() => [...picks.value.entries()]);

function clear() {
	picks.value.clear();
}
</script>

<style>
.pe-tray {
	flex: none;
	display: flex;
	flex-direction: column;
	width: 340px;
	max-height: calc(100vh - 220px);
	min-height: 320px;
	background: var(--fg-color);
	border: 1px solid var(--border-color);
	border-radius: var(--radius);
	font-size: var(--text-sm);
	color: var(--text-color);
}
.pe-tray-head {
	display: flex;
	align-items: center;
	gap: var(--margin-sm);
	padding: var(--padding-sm) var(--padding-md);
	border-bottom: 1px solid var(--border-color);
}
.pe-tray-title {
	flex: 1;
	font-weight: 600;
}
.pe-tray-list {
	flex: 1;
	overflow-y: auto;
}
.pe-tray-row {
	display: flex;
	align-items: center;
	gap: var(--margin-sm);
	padding: var(--padding-sm) var(--padding-md);
	border-bottom: 1px solid var(--border-color);
}
.pe-tray-body {
	flex: 1;
	min-width: 0;
}
.pe-tray-remove {
	flex: none;
	border: 0;
	background: none;
	color: var(--text-muted);
	cursor: pointer;
}
.pe-tray-remove:hover {
	color: var(--red-500);
}
</style>
