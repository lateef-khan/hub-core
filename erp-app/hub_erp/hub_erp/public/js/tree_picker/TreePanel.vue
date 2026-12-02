<!-- License: MIT -->
<!-- The list under a tree Link field's box (panel.js holds its state). Each row is our own small part drawn with the look of
The framework's UI kit's Tree (32 px rows, a 20 px chevron, 20 px steps, connector lines, Desk's Espresso colors), in one flat list that the
shared VirtualList draws a window of, so a tree of any size puts about 20 rows in the page. The arrow opens or closes a group;
the name picks it. The list ends with the framework's own rows ("Create a new ...", "Advanced Search"), and has no key hints, as
the framework's list has none. A mousedown in the list keeps the focus in the box, so the box's blur means the person left. -->
<template>
	<div v-if="state.shown" class="hub-tree-panel" @mousedown.prevent>
		<VirtualList
			v-if="state.entries.length"
			ref="list"
			class="hub-tree-scroll"
			:items="state.entries"
			:item-key="keyOf"
			:row-height="ROW_HEIGHT"
			:overscan="8"
			role="listbox"
		>
			<template #default="{ rows, totalSize }">
				<div class="hub-tree-rows" :style="{ height: `${totalSize}px` }">
					<div
						v-for="one in rows"
						:key="one.key"
						:class="rowClass(one.item)"
						:style="{ transform: `translateY(${one.start}px)`, paddingLeft: `${one.item.level * INDENT}px` }"
						:data-key="keyOf(one.item)"
						:role="one.item.kind === 'row' ? 'option' : undefined"
						:aria-selected="one.item.kind === 'row' ? state.focus === one.item.name : undefined"
						@click="click(one.item)"
					>
						<span v-for="(line, i) in guides(one.item)" :key="i" :class="line.cls" :style="{ left: `${line.left}px` }"></span>
						<span
							v-if="one.item.kind === 'row' && one.item.node.has_children"
							class="hub-tree-chevron"
							:title="one.item.open ? __('Close') : __('Open')"
							@click.stop="toggle(one.item.name)"
						>
							<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
								<path d="m9 18 6-6-6-6" />
							</svg>
						</span>
						<span v-else class="hub-tree-spacer"></span>
						<span v-if="one.item.kind === 'loading'" class="hub-tree-label">{{ __("Loading...") }}</span>
						<span v-else-if="one.item.kind === 'more'" class="hub-tree-label">{{ __("Show more") }}</span>
						<span v-else class="hub-tree-label" :title="one.item.name">
							<template v-for="(part, i) in parts(one.item.name, one.item)" :key="i">
								<mark v-if="part.hit">{{ part.text }}</mark><template v-else>{{ part.text }}</template>
							</template>
							<span v-if="titleOf(one.item)" class="hub-tree-title">
								<template v-for="(part, i) in parts(titleOf(one.item), one.item)" :key="i">
									<mark v-if="part.hit">{{ part.text }}</mark><template v-else>{{ part.text }}</template>
								</template>
							</span>
						</span>
						<span v-if="one.item.kind === 'row' && one.item.name === state.selected" class="hub-tree-check" v-html="frappe.utils.icon('check', 'sm')"></span>
					</div>
				</div>
			</template>
		</VirtualList>
		<div v-if="message" class="hub-tree-message">{{ message }}</div>
		<div v-if="state.note" class="hub-tree-note" v-html="state.note"></div>
		<div class="hub-tree-actions">
			<div
				v-for="action in state.actions"
				:key="action.key"
				:class="['hub-tree-row', 'hub-tree-action', { 'is-focus': state.focus === action.key }]"
				:data-key="action.key"
				@click="runAction(action.key)"
			>
				<span v-if="action.icon" class="hub-tree-icon" v-html="frappe.utils.icon(action.icon, 'sm')"></span>
				<span class="hub-tree-label">{{ action.label }}</span>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue";
import VirtualList from "../virtual_list/VirtualList.vue";

const props = defineProps({
	state: { type: Object, required: true },
	toggle: { type: Function, required: true },
	pick: { type: Function, required: true },
	more: { type: Function, required: true },
	runAction: { type: Function, required: true },
});

const ROW_HEIGHT = 32;
const INDENT = 20;
// Where a level's guide line runs: under the middle of the chevron of the row above.
const GUIDE_X = 12;

const list = ref(null);
const __ = window.__;
const frappe = window.frappe;

const keyOf = (entry) => (entry.kind === "row" ? entry.name : entry.key);

function rowClass(entry) {
	return [
		"hub-tree-row",
		`is-${entry.kind}`,
		{
			"is-open": entry.open,
			"is-focus": entry.kind === "row" && props.state.focus === entry.name,
			"is-selected": entry.kind === "row" && props.state.selected === entry.name,
			"is-dim": entry.kind === "row" && ((props.state.text && !entry.match) || !entry.node.pickable),
		},
	];
}

// The connector lines of the framework's UI kit's Tree, drawn by each row: the lines of the levels above that go on past it, and its
// own elbow (a "└" for the last row of a group).
function guides(entry) {
	if (!entry.level) return [];

	const lines = [];
	for (let i = 0; i < entry.level - 1; i++) {
		if (entry.lines[i + 1]) lines.push({ cls: "hub-tree-guide", left: i * INDENT + GUIDE_X });
	}

	const left = (entry.level - 1) * INDENT + GUIDE_X;
	if (entry.last) lines.push({ cls: "hub-tree-guide is-elbow", left });
	else lines.push({ cls: "hub-tree-guide", left }, { cls: "hub-tree-guide is-tee", left });
	return lines;
}

// A row's title (an Employee's name, where the name is a code), when its name does not already hold it.
function titleOf(entry) {
	const title = entry.node.title;
	return title && !entry.name.toLowerCase().includes(title.toLowerCase()) ? title : null;
}

// `value` with the searched text marked, on a row the search found.
function parts(value, entry) {
	const text = props.state.text.trim();
	const at = text && entry.match ? value.toLowerCase().indexOf(text.toLowerCase()) : -1;
	if (at < 0) return [{ text: value, hit: false }];

	return [
		{ text: value.slice(0, at), hit: false },
		{ text: value.slice(at, at + text.length), hit: true },
		{ text: value.slice(at + text.length), hit: false },
	];
}

function click(entry) {
	if (entry.kind === "row") props.pick(entry.name);
	else if (entry.kind === "more") props.more(entry.parent);
}

const message = computed(() => {
	const { state } = props;
	if (state.status === "failed") return __("Could not load the list. Close it and try again.");
	if (state.status === "loading" || state.searching) return __("Loading...");
	if (state.text.trim() && !state.entries.length) return __("No {0} matches {1}", [__(state.doctype), `"${state.text.trim()}"`]);
	return null;
});

// Keep the row the keys moved to, or the field's value, in view. The window may not have drawn it yet, so it is found by its
// place in the list.
watch(
	() => [props.state.focus, props.state.entries],
	([focus, entries]) =>
		nextTick(() => {
			const at = focus ? entries.findIndex((entry) => keyOf(entry) === focus) : -1;
			if (at >= 0) list.value?.scrollToIndex(at, { align: "auto" });
		})
);
</script>

<style>
.hub-tree-panel {
	position: absolute;
	top: calc(100% + 4px);
	left: 0;
	right: 0;
	z-index: 1020;
	background: var(--surface-modal, var(--fg-color));
	border-radius: var(--border-radius-md, 8px);
	box-shadow: var(--shadow-lg);
	padding: 4px;
	min-width: 240px;
}
.hub-tree-scroll {
	max-height: 320px;
	overflow: auto;
}
.hub-tree-rows {
	position: relative;
}
.hub-tree-row {
	position: absolute;
	left: 0;
	right: 0;
	top: 0;
	height: 32px;
	display: flex;
	align-items: center;
	gap: 4px;
	padding-right: 8px;
	border-radius: 6px;
	cursor: pointer;
	color: var(--ink-gray-8);
	font-size: var(--text-base, 14px);
	user-select: none;
}
.hub-tree-action {
	position: relative;
}
.hub-tree-row:hover {
	background: var(--surface-gray-2);
}
.hub-tree-row.is-focus {
	background: var(--surface-gray-3);
}
.hub-tree-row.is-selected .hub-tree-label {
	font-weight: 600;
	color: var(--ink-gray-9);
}
.hub-tree-row.is-dim .hub-tree-label,
.hub-tree-row.is-loading .hub-tree-label {
	color: var(--ink-gray-5);
}
.hub-tree-row.is-more .hub-tree-label {
	color: var(--ink-blue-3, var(--ink-gray-7));
}
.hub-tree-chevron,
.hub-tree-spacer {
	flex: none;
	width: 20px;
	height: 20px;
	margin-left: 2px;
}
.hub-tree-chevron {
	display: flex;
	align-items: center;
	justify-content: center;
	border-radius: 4px;
	color: var(--ink-gray-5);
}
.hub-tree-chevron:hover {
	background: var(--surface-gray-4, var(--surface-gray-3));
	color: var(--ink-gray-8);
}
.hub-tree-chevron svg {
	width: 14px;
	height: 14px;
	transition: transform 150ms;
}
.hub-tree-row.is-open .hub-tree-chevron svg {
	transform: rotate(90deg);
}
.hub-tree-label {
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.hub-tree-title {
	margin-left: 8px;
	color: var(--ink-gray-5);
}
.hub-tree-label mark {
	padding: 0;
	border-radius: 2px;
	background: var(--surface-amber-2, #fff0bf);
	color: inherit;
}
.hub-tree-check {
	margin-left: auto;
	color: var(--ink-gray-7);
	display: flex;
}
.hub-tree-icon {
	display: flex;
	margin: 0 2px 0 4px;
	color: var(--ink-gray-6);
}
.hub-tree-guide {
	position: absolute;
	top: 0;
	bottom: 0;
	border-left: 1px solid var(--outline-gray-2);
	pointer-events: none;
}
.hub-tree-guide.is-elbow {
	bottom: 50%;
	width: 8px;
	border-bottom: 1px solid var(--outline-gray-2);
	border-bottom-left-radius: 6px;
}
.hub-tree-guide.is-tee {
	top: 50%;
	bottom: auto;
	width: 8px;
	border-left: 0;
	border-top: 1px solid var(--outline-gray-2);
}
.hub-tree-message,
.hub-tree-note {
	padding: 6px 8px;
	color: var(--ink-gray-5);
	font-size: var(--text-sm, 13px);
}
.hub-tree-actions {
	border-top: 1px solid var(--outline-gray-1);
	margin-top: 4px;
	padding-top: 4px;
}
.hub-tree-actions:empty {
	display: none;
}
</style>
