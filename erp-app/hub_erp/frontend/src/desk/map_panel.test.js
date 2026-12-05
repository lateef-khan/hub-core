// The map the Field Service page and the Contractor Explorer share (hub_erp/public/js/map/MapPanel.vue), as a caller uses
// it, drawn by Leaflet 1.2.0, the version the framework ships. jsdom lays nothing out, so the map is given a size: Leaflet reads
// it from the map's element, and the cluster group draws only the pins inside it.
import { flushPromises, mount } from "@vue/test-utils";
import L from "leaflet";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { PLUGINS } from "../../../hub_erp/public/js/map/load_leaflet.js";
import { MapPanel } from "../shared/map.js";
import { addLeafletPlugins } from "./leaflet_plugins.js";

// Three of the lab's visits (the maps design, section 5.1) and one whose Address has no point.
const STADIUM = { id: "TASK-1", lat: 40.0016458, lng: -83.0197374, label: "Visit: Ohio Stadium" };
const ZOO = { id: "TASK-2", lat: 40.1562, lng: -83.1179, label: "Visit: Columbus Zoo" };
const EASTON = { id: "TASK-3", lat: 40.0506, lng: -82.9154, label: "Visit: Easton" };
const UNPLACED = { id: "TASK-4", lat: null, lng: null, label: "Visit: no point" };

// jsdom has no canvas. Leaflet.heat draws each point onto one with `globalAlpha` as its strength (simpleheat's `draw`): the
// stand-in keeps those values and draws nothing.
const alphas = [];

function canvasContext() {
	const drawn = {
		getImageData: (_x, _y, width, height) => ({ data: new Uint8ClampedArray(width * height * 4) }),
		createLinearGradient: () => ({ addColorStop: () => {} }),
	};
	return new Proxy(drawn, {
		get: (target, key) => (key in target ? target[key] : () => {}),
		set: (target, key, value) => {
			if (key === "globalAlpha") alphas.push(value);
			target[key] = value;
			return true;
		},
	});
}

const SIZE = { clientWidth: 800, clientHeight: 600 };
const jsdomSize = Object.fromEntries(Object.keys(SIZE).map((key) => [key, Object.getOwnPropertyDescriptor(Element.prototype, key)]));

async function mountMap(props) {
	const wrapper = mount(MapPanel, { props, attachTo: document.body.appendChild(document.createElement("div")) });
	await flushPromises();
	return wrapper;
}

const pins = (wrapper) => wrapper.findAll(".leaflet-marker-icon:not(.marker-cluster)");
// A pin is named by its label for a screen reader; the label shows in a tooltip.
const titles = (wrapper) => pins(wrapper).map((pin) => pin.attributes("aria-label")).sort();
const pinOf = (wrapper, label) => pins(wrapper).find((pin) => pin.attributes("aria-label") === label);
const tooltip = (wrapper) => wrapper.find(".leaflet-tooltip");

beforeAll(async () => {
	for (const [key, value] of Object.entries(SIZE)) {
		Object.defineProperty(Element.prototype, key, { get: () => value, configurable: true });
	}

	window.L = L;
	addLeafletPlugins();
	vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(canvasContext);
});

afterAll(() => {
	for (const [key, descriptor] of Object.entries(jsdomSize)) {
		Object.defineProperty(Element.prototype, key, descriptor);
	}
});

beforeEach(() => {
	alphas.length = 0;
	window.__ = (text) => text;
	window.L = L;
	window.frappe = {
		require: vi.fn(),
		utils: {
			map_defaults: {
				center: [19.08, 72.8961],
				zoom: 13,
				image_path: "/assets/frappe/images/leaflet/",
				tiles: { default_tile: { url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png", options: { attribution: "OSM" } } },
			},
		},
	};
});

afterEach(() => {
	document.body.innerHTML = "";
	delete window.frappe;
});

describe("MapPanel", () => {
	it("draws a pin for each point that has a place, and none for one that has not", async () => {
		const wrapper = await mountMap({ points: [STADIUM, ZOO, EASTON, UNPLACED] });

		expect(titles(wrapper)).toEqual(["Visit: Columbus Zoo", "Visit: Easton", "Visit: Ohio Stadium"]);
	});

	it("reports the point whose pin is clicked", async () => {
		const wrapper = await mountMap({ points: [STADIUM, ZOO] });

		await pinOf(wrapper, "Visit: Columbus Zoo").trigger("click");

		expect(wrapper.emitted("pick")).toEqual([["TASK-2"]]);
	});

	it("draws the new points when the caller's points change", async () => {
		const wrapper = await mountMap({ points: [STADIUM, ZOO] });

		await wrapper.setProps({ points: [EASTON] });

		expect(titles(wrapper)).toEqual(["Visit: Easton"]);
	});

	it("loads the framework's Leaflet when the page has none yet, then the plugins", async () => {
		const { markerClusterGroup, ExtraMarkers, heatLayer } = L;
		delete window.L;
		delete L.markerClusterGroup;
		delete L.ExtraMarkers;
		delete L.heatLayer;
		window.frappe.require.mockImplementation(async (assets) => {
			if (assets === PLUGINS) {
				Object.assign(L, { markerClusterGroup, ExtraMarkers, heatLayer });
			} else {
				window.L = L;
			}
		});

		const wrapper = await mountMap({ points: [STADIUM] });

		expect(window.frappe.require.mock.calls).toEqual([[["leaflet.bundle.js", "leaflet.bundle.css"]], [PLUGINS]]);
		expect(pins(wrapper)).toHaveLength(1);
	});

	it("loads the framework's Leaflet when window.L is only a stub of a plugin, which holds no Leaflet", async () => {
		// A fresh Desk page: a plugin has run before Leaflet and left an `L` that holds just its own part.
		const { markerClusterGroup, ExtraMarkers, heatLayer } = L;
		delete L.markerClusterGroup;
		delete L.ExtraMarkers;
		delete L.heatLayer;
		window.L = { ExtraMarkers };
		window.frappe.require.mockImplementation(async (assets) => {
			if (assets === PLUGINS) {
				Object.assign(L, { markerClusterGroup, ExtraMarkers, heatLayer });
			} else {
				window.L = L;
			}
		});

		const wrapper = await mountMap({ points: [STADIUM] });

		expect(window.frappe.require.mock.calls).toEqual([[["leaflet.bundle.js", "leaflet.bundle.css"]], [PLUGINS]]);
		expect(pins(wrapper)).toHaveLength(1);
	});

	it("colours a pin with its point's colour, and blue when it has none", async () => {
		const wrapper = await mountMap({ points: [{ ...STADIUM, colour: "orange-dark" }, ZOO] });

		// Leaflet.ExtraMarkers names a pin's look `extra-marker-<shape>-<colour>` (its CSS).
		expect(pinOf(wrapper, "Visit: Ohio Stadium").classes()).toContain("extra-marker-circle-orange-dark");
		expect(pinOf(wrapper, "Visit: Columbus Zoo").classes()).toContain("extra-marker-circle-blue");
	});

	it("shows pins close together as one cluster with their count", async () => {
		const twin = { id: "TASK-5", lat: STADIUM.lat + 0.0005, lng: STADIUM.lng + 0.0005, label: "Visit: next door" };

		const wrapper = await mountMap({ points: [STADIUM, twin, ZOO, EASTON] });
		await wrapper.vm.$nextTick();

		const cluster = wrapper.find(".marker-cluster");
		expect(cluster.text()).toBe("2");
		expect(pins(wrapper)).toHaveLength(2);
	});

	it("turns the heat layer on with the Heat box of a map that asks for one", async () => {
		const wrapper = await mountMap({ points: [STADIUM, ZOO, EASTON], heat: true });

		const box = wrapper.find(".leaflet-control-layers-overlays label");
		expect(box.text()).toBe("Heat");
		await box.find("input").trigger("click");

		expect(wrapper.find("canvas.leaflet-heatmap-layer").exists()).toBe(true);
	});

	// Leaflet.heat's README: `maxZoom` is the "zoom level where the points reach maximum intensity". A lone point of
	// intensity 1 at that zoom is drawn at full strength, 1; at the map's own top zoom a city-wide map drew it near 0.
	it("draws a lone point at full strength at any zoom the map shows", async () => {
		const wrapper = await mountMap({ points: [STADIUM], heat: true });
		await wrapper.find(".leaflet-control-layers-overlays input").trigger("click");
		expect(alphas.at(-1)).toBe(1);

		await wrapper.find(".leaflet-control-zoom-out").trigger("click");
		await wrapper.find(".leaflet-control-zoom-out").trigger("click");

		expect(alphas.at(-1)).toBe(1);
	});

	it("shows a pin's label in a tooltip while the mouse is on it", async () => {
		const wrapper = await mountMap({ points: [STADIUM, ZOO] });

		await pinOf(wrapper, "Visit: Columbus Zoo").trigger("mouseover");

		expect(tooltip(wrapper).text()).toBe("Visit: Columbus Zoo");
	});

	it("reports the point the mouse is on, and none when it leaves", async () => {
		const wrapper = await mountMap({ points: [STADIUM, ZOO] });

		await pinOf(wrapper, "Visit: Columbus Zoo").trigger("mouseover");
		await pinOf(wrapper, "Visit: Columbus Zoo").trigger("mouseout");

		expect(wrapper.emitted("hover")).toEqual([["TASK-2"], [null]]);
	});

	it("lights the pin of the hovered point in red with its tooltip, and puts it back when the hover moves on", async () => {
		const wrapper = await mountMap({ points: [STADIUM, ZOO] });

		await wrapper.setProps({ hovered: "TASK-2" });

		expect(pinOf(wrapper, "Visit: Columbus Zoo").classes()).toContain("extra-marker-circle-red");
		expect(tooltip(wrapper).text()).toBe("Visit: Columbus Zoo");

		await wrapper.setProps({ hovered: "TASK-1" });

		expect(pinOf(wrapper, "Visit: Columbus Zoo").classes()).toContain("extra-marker-circle-blue");
		expect(pinOf(wrapper, "Visit: Ohio Stadium").classes()).toContain("extra-marker-circle-red");
	});

	describe("with an origin, the searched place", () => {
		// COSI, the lab's visit place (the maps design, section 5.1). The box around it is worked by hand: the Zoo is the
		// farthest north-south (0.1965472°) and east-west (0.1112322°), so the box is COSI ± those.
		const COSI = { id: "near", lat: 39.9596528, lng: -83.0066678, label: "COSI" };
		const AROUND_COSI = [
			[39.7631056, -83.1179],
			[40.1562, -82.8954356],
		];

		function expectFittedTo(fit, [[south, west], [north, east]]) {
			const [[s, w], [n, e]] = fit.mock.calls.at(-1)[0];
			expect([s, w, n, e].map((value) => value.toFixed(7))).toEqual([south, west, north, east].map((value) => value.toFixed(7)));
		}

		it("centres the map on it and zooms to its nearest points; more points do not move the map, a new origin does", async () => {
			const fit = vi.spyOn(L.Map.prototype, "fitBounds");
			const wrapper = await mountMap({ points: [COSI, STADIUM, ZOO, EASTON], origin: "near" });

			expectFittedTo(fit, AROUND_COSI);
			const fits = fit.mock.calls.length;

			await wrapper.setProps({ points: [COSI, STADIUM, ZOO, EASTON, { id: "TASK-6", lat: 41.4993, lng: -81.6944, label: "Cleveland" }] });
			expect(fit.mock.calls.length).toBe(fits);

			await wrapper.setProps({ points: [{ ...COSI, lat: 40.0016458, lng: -83.0197374 }, ZOO] });
			// The Stadium to the Zoo: 0.1545542° north, 0.0981626° west.
			expectFittedTo(fit, [
				[39.8470916, -83.1179],
				[40.1562, -82.9215748],
			]);
			fit.mockRestore();
		});
	});
});
