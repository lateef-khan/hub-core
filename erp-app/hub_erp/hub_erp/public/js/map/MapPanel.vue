<!-- License: MIT -->
<!--
The map the Field Service page and the Contractor Explorer share, on the framework's own Leaflet and tiles
(`frappe.utils.map_defaults`). It draws a pin for each point that has a place (map/pin_layer.js), fits the map to them, and reports the point
whose pin is clicked (`pick`). A point is `{ id, lat, lng, label }`. With `heat`, a Heat box on the map turns on a
heat layer of the points (map/heat_layer.js).
Hover, on a device with a mouse: `hover` reports the point the mouse is on (null when it leaves), and the pin of the
`hovered` point is lit, so a list beside the map can light its row and its pin together.
With `origin`, the id of a searched place's point, the map centres on that place and zooms to its nearest points
(map/near_view.js); it moves again only when the place moves, not when more points come in.
Until the user pans or zooms, a change of the map's size fits it again to the same view: a dialog can draw the map
before its box has its last size.
-->
<template>
	<div ref="host" class="hub-map"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";

import { addHeat, heatPoints } from "./heat_layer.js";
import { loadLeaflet } from "./load_leaflet.js";
import { nearBounds } from "./near_view.js";
import { highlightPin, pinLayer } from "./pin_layer.js";

const props = defineProps({
	points: { type: Array, required: true },
	heat: { type: Boolean, default: false },
	hovered: { type: String, default: null },
	origin: { type: String, default: null },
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
// Where the origin was when the map last zoomed to it ("lat,lng"), so more points coming in do not move the map.
let zoomedTo = null;
// The bounds of the last fit, and whether the user has moved the map since it (so a size change does not undo that).
let fitted = null;
let moved = false;
// Not animated: Leaflet drops a fit that comes while a zoom animation runs, so a refit for a second size change would be lost.
const FIT = { padding: [32, 32], maxZoom: 15, animate: false };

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

	// The user moves the map with the mouse, a finger, the wheel or the keys. Leaflet's own move events cannot tell:
	// they fire for a fit too, an animated one a frame later.
	for (const type of ["pointerdown", "wheel", "keydown"]) {
		host.value.addEventListener(type, () => (moved = true), { passive: true });
	}
	draw(L);

	// A page that moves the map (beside a list, then above it) changes its box without a window resize, which Leaflet
	// does not notice. A fit made at the old size is wrong at the new one, so it is made again.
	sizeWatcher = new ResizeObserver(() => {
		if (!map) {
			return;
		}

		map.invalidateSize();
		fitted && !moved && fitTo(fitted);
	});
	sizeWatcher.observe(host.value);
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
	fit();
}

function fit() {
	const origin = props.origin && props.points.find((point) => point.id === props.origin && point.lat != null && point.lng != null);
	if (!origin) {
		zoomedTo = null;
		fitted = null;
		if (pins.getLayers().length) {
			fitTo(pins.getBounds());
		}

		return;
	}

	const place = `${origin.lat},${origin.lng}`;
	if (place === zoomedTo) {
		return;
	}

	zoomedTo = place;
	fitTo(
		nearBounds(
			origin,
			props.points.filter((point) => point !== origin),
		),
	);
}

function fitTo(bounds) {
	fitted = bounds;
	moved = false;
	map.fitBounds(bounds, FIT);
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
