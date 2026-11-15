<!-- License: MIT -->
<!--
The map the Field Service page and the Contractor Explorer share, on Frappe's own Leaflet and tiles
(`frappe.utils.map_defaults`). It draws a pin for each point that has a place (map/pin_layer.js), fits the map to them, and reports the point
whose pin is clicked (`pick`). A point is `{ id, lat, lng, label }`. With `heat`, a Heat box on the map turns on a
heat layer of the points (map/heat_layer.js).
Hover, on a device with a mouse: `hover` reports the point the mouse is on (null when it leaves), and the pin of the
`hovered` point is lit, so a list beside the map can light its row and its pin together.
-->
<template>
	<div ref="host" class="hub-map"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";

import { addHeat, heatPoints } from "./heat_layer.js";
import { loadLeaflet } from "./load_leaflet.js";
import { highlightPin, pinLayer } from "./pin_layer.js";

const props = defineProps({
	points: { type: Array, required: true },
	heat: { type: Boolean, default: false },
	hovered: { type: String, default: null },
});
const emit = defineEmits(["pick", "hover"]);

const host = ref(null);
// Leaflet's own objects are kept out of Vue's reactivity: Vue's proxies break Leaflet's identity checks.
let map = null;
let pins = null;
let heat = null;
let byId = new Map();
let lit = null;
let gone = false;
let sizeWatcher = null;

onMounted(async () => {
	const L = await loadLeaflet();
	if (gone) {
		return;
	}

	const defaults = window.frappe.utils.map_defaults;
	L.Icon.Default.imagePath = defaults.image_path;
	map = L.map(host.value).setView(defaults.center, defaults.zoom);
	L.tileLayer(defaults.tiles.default_tile.url, defaults.tiles.default_tile.options).addTo(map);
	if (props.heat) {
		heat = addHeat(L, map);
	}

	draw(L);

	// A page that moves the map (beside a list, then above it) changes its box without a window resize, which Leaflet
	// does not notice.
	if (typeof ResizeObserver !== "undefined") {
		sizeWatcher = new ResizeObserver(() => map?.invalidateSize());
		sizeWatcher.observe(host.value);
	}
});

watch(
	() => props.points,
	() => map && draw(window.L),
);

watch(
	() => props.hovered,
	() => map && light(window.L),
);

onBeforeUnmount(() => {
	gone = true;
	sizeWatcher?.disconnect();
	map?.remove();
	map = null;
});

function draw(L) {
	pins && map.removeLayer(pins);
	pins = pinLayer(L, props.points, { pick: (id) => emit("pick", id), hover }).addTo(map);
	byId = new Map(pins.getLayers().map((pin) => [pin.hubPoint.id, pin]));
	lit = null;
	light(L);
	heat?.setLatLngs(heatPoints(props.points));
	if (pins.getLayers().length) {
		map.fitBounds(pins.getBounds(), { padding: [32, 32], maxZoom: 15 });
	}
}
// On a touch screen a tap is a click: it keeps its action, and lights nothing.
function hover(id) {
	if (window.matchMedia?.("(hover: hover)").matches ?? true) {
		emit("hover", id);
	}
}

function light(L) {
	const pin = byId.get(props.hovered) || null;
	if (pin === lit) {
		return;
	}

	lit && highlightPin(L, lit, false);
	pin && highlightPin(L, pin, true);
	lit = pin;
}
</script>

<style>
.hub-map {
	width: 100%;
	height: 100%;
	min-height: 240px;
	z-index: 0;
}
</style>
