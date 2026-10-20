<template>
	<aside class="pe-tray" :aria-label="__('Picked parts')">
		<div class="pe-tray-head">
			<span class="pe-tray-title">{{ __("Picked ({0})", [picks.size]) }}</span>
			<button class="btn btn-default btn-xs" @click="clear">{{ __("Clear") }}</button>
			<button class="btn btn-default btn-xs" :title="__('Hide')" :aria-label="__('Hide')" @click="store.trayHidden = true">
				&times;
			</button>
		</div>
		<div class="pe-tray-list">
			<div v-for="pick in list" :key="pick.item_code" class="pe-tray-row">
				<div class="pe-tray-name">
					<b>{{ pick.item_code }}</b> {{ pick.item_name }}
				</div>
				<input
					class="form-control input-xs pe-tray-qty"
					:class="{ invalid: !(pick.qty > 0) }"
					type="number"
					min="0"
					step="any"
					:value="pick.qty"
					:aria-label="__('Qty')"
					@change="changeQty(pick.item_code, $event.target.value)"
				/>
				<span class="pe-tray-uom">{{ pick.stock_uom }}</span>
				<div class="pe-tray-source text-muted">{{ sourceText(pick.source, __) }}</div>
				<button
					class="pe-tray-remove"
					:title="__('Remove')"
					:aria-label="__('Remove {0}', [pick.item_code])"
					@click="removePick(picks, pick.item_code)"
				>
					&times;
				</button>
			</div>
		</div>
	</aside>
</template>

<script setup>
import { computed } from "vue";
import { removePick, setQty, sourceText } from "./picks.js";

// `store` is the grid's: the picks (a Map by item code) and whether the user hid the tray.
const props = defineProps({ store: { type: Object, required: true } });

const __ = window.__;
const picks = computed(() => props.store.picks);
const list = computed(() => [...picks.value.values()]);

function clear() {
	picks.value.clear();
}

// The quantity is typed here and not in the grid: the grid draws only the rows on screen. An empty box is not a
// quantity, so it stays invalid until the user types one.
function changeQty(itemCode, text) {
	setQty(picks.value, itemCode, text === "" ? NaN : Number(text));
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
	border-radius: var(--border-radius-md);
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
	display: grid;
	grid-template-columns: minmax(0, 1fr) auto 32px auto;
	gap: 2px var(--margin-sm);
	align-items: center;
	padding: var(--padding-sm) var(--padding-md);
	border-bottom: 1px solid var(--border-color);
}
.pe-tray-name,
.pe-tray-source {
	grid-column: 1;
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.pe-tray-source {
	grid-row: 2;
	font-size: var(--text-xs);
}
.pe-tray-qty {
	width: 76px;
	text-align: right;
}
.pe-tray-qty.invalid {
	border-color: var(--red-500);
}
.pe-tray-uom {
	color: var(--text-muted);
}
.pe-tray-remove {
	grid-row: 1 / 3;
	grid-column: 4;
	border: 0;
	background: none;
	color: var(--text-muted);
	cursor: pointer;
}
.pe-tray-remove:hover {
	color: var(--red-500);
}
</style>
