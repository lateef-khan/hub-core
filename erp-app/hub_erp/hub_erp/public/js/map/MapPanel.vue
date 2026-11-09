<!-- License: MIT -->
<!--
The map the Field Service page and the Contractor Explorer share, on Frappe's own Leaflet and tiles
(`frappe.utils.map_defaults`). It draws a pin for each point that has a place, fits the map to them, and reports the point
whose pin is clicked (`pick`). A point is `{ id, lat, lng, label }`.
-->
<template>
	<div ref="host" class="hub-map"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";

import { loadLeaflet } from "./load_leaflet.js";

const props = defineProps({ points: { type: Array, required: true } });
const emit = defineEmits(["pick"]);

const host = ref(null);
// Leaflet's own objects are kept out of Vue's reactivity: Vue's proxies break Leaflet's identity checks.
let map = null;
let pins = null;
let gone = false;

onMounted(async () => {
	const L = await loadLeaflet();
	if (gone) {
		return;
	}

	const defaults = window.frappe.utils.map_defaults;
	L.Icon.Default.imagePath = defaults.image_path;
	map = L.map(host.value).setView(defaults.center, defaults.zoom);
	L.tileLayer(defaults.tiles.default_tile.url, defaults.tiles.default_tile.options).addTo(map);
	pins = L.featureGroup().addTo(map);

	draw(L);
});

watch(
	() => props.points,
	() => map && draw(window.L),
);

onBeforeUnmount(() => {
	gone = true;
	map?.remove();
	map = null;
});

function draw(L) {
	pins.clearLayers();
	for (const point of props.points) {
		if (point.lat == null || point.lng == null) {
			continue;
		}

		L.marker([point.lat, point.lng], { title: point.label })
			.on("click", () => emit("pick", point.id))
			.addTo(pins);
	}

	if (pins.getLayers().length) {
		map.fitBounds(pins.getBounds(), { padding: [32, 32], maxZoom: 15 });
	}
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
