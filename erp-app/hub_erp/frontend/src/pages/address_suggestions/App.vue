<!-- License: MIT -->
<!-- The suggestions under an address box, as the captain's board showed them: up to 5 rows (the street in bold, the city, state
     and zip under it), then a thin grey credit line naming the service that answered and OpenStreetMap for its data. A pick fills
     the screen's fields (the loader's `fill`). A box no service answers for stays a plain text box: the list does not open. -->
<template>
	<div
		v-if="open"
		:id="listId"
		role="listbox"
		:aria-label="__('Address suggestions')"
		class="absolute inset-x-0 top-full z-50 mt-1 overflow-hidden rounded-lg bg-surface-elevation-2 text-base shadow-2xl ring-1 ring-outline-gray-1"
	>
		<div
			v-for="(place, index) in places"
			:id="`${listId}-${index}`"
			:key="place.id"
			role="option"
			:aria-selected="index === active"
			class="cursor-pointer px-2.5 py-2.5 sm:py-1.5"
			:class="index === active ? 'bg-surface-gray-2' : ''"
			@mousedown.prevent="choose(index)"
			@mouseenter="active = index"
		>
			<div class="truncate font-semibold text-ink-gray-9">{{ place.main }}</div>
			<div class="truncate text-sm text-ink-gray-5">{{ place.sub }}</div>
		</div>
		<div v-if="!places.length" class="px-2.5 py-2 text-ink-gray-5">
			{{ __("No address found. Type the address yourself.") }}
		</div>
		<div
			v-if="credit || osm"
			data-credit
			class="flex flex-wrap justify-between gap-x-2 border-t border-outline-gray-1 bg-surface-gray-1 px-2.5 py-1 text-xs text-ink-gray-5"
		>
			<a v-if="credit" :href="credit.url" target="_blank" rel="noopener" @mousedown.prevent>{{ credit.text }}</a>
			<span v-else />
			<a v-if="osm" :href="OSM_URL" target="_blank" rel="noopener" @mousedown.prevent>© OpenStreetMap contributors</a>
		</div>
	</div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";

import { useHost } from "../../shared/host.js";
import { __ } from "../../shared/i18n.js";

// The pause in the typing after which the list asks, so a fast typist makes one call, not one per key.
const PAUSE_MS = 300;
const MIN_LETTERS = 3;
const OSM_URL = "https://www.openstreetmap.org/copyright";

const props = defineProps({
	input: { type: Object, required: true },
	// `{ text, answer }`: the answer the loader already has for the text first typed.
	first: { type: Object, default: null },
});
const host = useHost();

const listId = `hub-address-list-${Math.random().toString(36).slice(2, 10)}`;
const open = ref(false);
const places = ref([]);
const credit = ref(null);
const osm = ref(false);
const active = ref(-1);

let timer = null;
// Each ask has a number; an answer to an older ask than the last one is dropped.
let asked = 0;
let stopped = false;

function show(answer) {
	if (answer?.enabled === false) {
		stopped = true;
		host.stop?.();
		close();
		return;
	}

	// No service answered: the box is a plain text box.
	if (!answer?.answered) {
		close();
		return;
	}

	places.value = answer.places;
	credit.value = answer.credit;
	osm.value = answer.osm;
	active.value = -1;
	open.value = true;
}

function close() {
	open.value = false;
	active.value = -1;
}

function ask(text) {
	const mine = ++asked;
	host
		.suggest(text)
		.then((answer) => {
			if (mine === asked && document.activeElement === props.input) show(answer);
		})
		.catch(() => mine === asked && close());
}

function onInput(event) {
	clearTimeout(timer);

	// The browser's own autofill, or a script, sets the value with no `inputType`: it is not typing, and opens no list.
	if (!event.inputType || stopped) {
		asked += 1;
		close();
		return;
	}

	const text = props.input.value.trim();
	if (text.length < MIN_LETTERS) {
		asked += 1;
		close();
		return;
	}

	timer = setTimeout(() => ask(text), PAUSE_MS);
}

function onKeydown(event) {
	if (!open.value) return;

	const count = places.value.length;
	if (event.key === "ArrowDown" && count) {
		active.value = (active.value + 1) % count;
	} else if (event.key === "ArrowUp" && count) {
		active.value = active.value <= 0 ? count - 1 : active.value - 1;
	} else if (event.key === "Enter" && active.value >= 0) {
		choose(active.value);
	} else if (event.key === "Escape") {
		// Closes the list, not the dialog around the box; what was typed stays.
		close();
		event.stopPropagation();
	} else {
		if (event.key === "Tab") close();
		return;
	}

	event.preventDefault();
}

function onBlur() {
	clearTimeout(timer);
	asked += 1;
	close();
}

function choose(index) {
	const place = places.value[index];
	close();
	if (!place) return;

	host
		.pick(place.id)
		.then((fields) => fields && host.fill(fields))
		.catch(() => {});
}

// The box is a combobox for a screen reader: it names the list and the row the arrows are on.
watch([open, active], () => {
	props.input.setAttribute("aria-expanded", String(open.value));
	if (open.value && active.value >= 0) props.input.setAttribute("aria-activedescendant", `${listId}-${active.value}`);
	else props.input.removeAttribute("aria-activedescendant");
});

onMounted(() => {
	const box = props.input;
	box.setAttribute("role", "combobox");
	box.setAttribute("aria-autocomplete", "list");
	box.setAttribute("aria-controls", listId);
	box.setAttribute("aria-expanded", "false");
	box.addEventListener("input", onInput);
	box.addEventListener("keydown", onKeydown);
	box.addEventListener("blur", onBlur);

	// The person may have typed on while the list loaded: the first answer is used only if it is still for the box's text.
	const text = box.value.trim();
	if (props.first && props.first.text === text) show(props.first.answer);
	else if (text.length >= MIN_LETTERS && document.activeElement === box) ask(text);
});

onBeforeUnmount(() => {
	clearTimeout(timer);
	props.input.removeEventListener("input", onInput);
	props.input.removeEventListener("keydown", onKeydown);
	props.input.removeEventListener("blur", onBlur);
});
</script>
