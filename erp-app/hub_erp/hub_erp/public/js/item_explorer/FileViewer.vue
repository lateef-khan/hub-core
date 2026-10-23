<template>
	<Teleport to="body">
		<div class="pe-viewer" role="dialog" aria-modal="true" :aria-label="title" @click.self="$emit('close')">
			<div class="pe-viewer-bar">
				<span class="pe-viewer-title" :title="title">{{ title }}</span>
				<span class="pe-viewer-count">{{ countText }}</span>
				<button class="pe-viewer-close" :title="__('Close')" :aria-label="__('Close')" @click="$emit('close')">&times;</button>
			</div>
			<button
				v-if="files.length > 1"
				class="pe-viewer-arrow pe-viewer-prev"
				:title="__('Previous')"
				:aria-label="__('Previous')"
				@click="$emit('step', -1)"
			>
				&#8249;
			</button>
			<div class="pe-viewer-stage" @click.self="$emit('close')">
				<img v-if="file && file.image" :key="file.url" class="pe-viewer-image" :src="file.url" :alt="file.name" />
				<div v-else-if="file" class="pe-viewer-other">
					<div class="pe-viewer-ext">{{ extensionOf(file.name) }}</div>
					<div class="pe-viewer-name">{{ file.name }}</div>
					<a class="btn btn-default btn-sm" :href="file.url" target="_blank" rel="noopener">{{ __("Open") }}</a>
					<a class="btn btn-default btn-sm" :href="file.url" :download="file.name">{{ __("Download") }}</a>
				</div>
				<div v-if="loading" class="pe-viewer-loading">{{ __("Loading...") }}</div>
			</div>
			<button
				v-if="files.length > 1"
				class="pe-viewer-arrow pe-viewer-next"
				:title="__('Next')"
				:aria-label="__('Next')"
				@click="$emit('step', 1)"
			>
				&#8250;
			</button>
		</div>
	</Teleport>
</template>

<script setup>
import { computed, onMounted, onUnmounted } from "vue";
import { extensionOf } from "./attachments.js";
import { actionOf } from "./viewer.js";

// `files`: the Item's files (`{url, name, image, src}`), `index`: the one on show, `itemCode`: the Item. Arrows and Escape
// work as the buttons do; the buttons and the keys only say what the user wants (`step`, `close`).
const props = defineProps({
	itemCode: { type: String, required: true },
	files: { type: Array, required: true },
	index: { type: Number, required: true },
	loading: { type: Boolean, default: false },
});
const emit = defineEmits(["close", "step"]);
const __ = window.__;

const file = computed(() => props.files[props.index]);
const title = computed(() => (file.value ? `${props.itemCode} - ${file.value.name}` : props.itemCode));
const countText = computed(() => (props.files.length ? `${props.index + 1} / ${props.files.length}` : ""));

function onKey(event) {
	const action = actionOf(event.key);
	if (!action) return;
	event.preventDefault();
	if (action === "close") emit("close");
	else emit("step", action === "next" ? 1 : -1);
}

onMounted(() => window.addEventListener("keydown", onKey));
onUnmounted(() => window.removeEventListener("keydown", onKey));
</script>

<style>
.pe-viewer {
	position: fixed;
	inset: 0;
	z-index: 1060;
	display: flex;
	align-items: stretch;
	background: rgba(0, 0, 0, 0.85);
	color: #fff;
}
.pe-viewer-bar {
	position: absolute;
	top: 0;
	left: 0;
	right: 0;
	display: flex;
	align-items: center;
	gap: 12px;
	padding: 10px 16px;
	background: rgba(0, 0, 0, 0.85);
	z-index: 1;
}
.pe-viewer-title {
	flex: 1;
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.pe-viewer-count {
	font-variant-numeric: tabular-nums;
	opacity: 0.8;
}
.pe-viewer-close,
.pe-viewer-arrow {
	border: 0;
	background: transparent;
	color: inherit;
	cursor: pointer;
	line-height: 1;
}
.pe-viewer-close {
	font-size: 28px;
}
.pe-viewer-arrow {
	flex: none;
	align-self: center;
	width: 56px;
	height: 100px;
	font-size: 56px;
	opacity: 0.8;
	z-index: 1;
}
.pe-viewer-arrow:hover,
.pe-viewer-close:hover {
	opacity: 1;
}
.pe-viewer-stage {
	flex: 1;
	min-width: 0;
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	padding: 56px 0 24px;
}
.pe-viewer-image {
	max-width: 100%;
	max-height: calc(100vh - 88px);
	object-fit: contain;
}
.pe-viewer-other {
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 12px;
	padding: 24px 32px;
	background: var(--card-bg, #fff);
	color: var(--text-color, #333);
	border-radius: 8px;
}
.pe-viewer-ext {
	font-size: 28px;
	font-weight: var(--weight-bold, 700);
}
.pe-viewer-name {
	max-width: 60vw;
	overflow-wrap: anywhere;
}
.pe-viewer-loading {
	position: absolute;
	bottom: 12px;
	opacity: 0.8;
}
</style>
