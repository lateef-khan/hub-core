// The map the Field Service page and the Contractor Explorer share (hub_erp/public/js/map/MapPanel.vue), as a caller uses
// it, drawn by Leaflet 1.2.0, the version Frappe ships. jsdom lays nothing out, so the map is given a size: Leaflet reads
// it from the map's element, and the cluster group draws only the pins inside it.
import { flushPromises, mount } from "@vue/test-utils";
import { readFileSync } from "node:fs";
import L from "leaflet";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { PLUGINS } from "../../../hub_erp/public/js/map/load_leaflet.js";
import { MapPanel } from "../shared/map.js";

// The plugins are plain scripts that add to the global `L`: each runs as the page runs it after Leaflet.
// From this package's folder, where `npm test` runs.
const LIB = "../hub_erp/public/js/lib/";

function addPlugins() {
	for (const file of ["leaflet_markercluster/leaflet.markercluster-src.js", "leaflet_extra_markers/js/leaflet.extra-markers.min.js"]) {
		new Function(readFileSync(LIB + file, "utf8")).call(window);
	}
}

// Three of the lab's visits (the maps design, section 5.1) and one whose Address has no point.
const STADIUM = { id: "TASK-1", lat: 40.0016458, lng: -83.0197374, label: "Visit: Ohio Stadium" };
const ZOO = { id: "TASK-2", lat: 40.1562, lng: -83.1179, label: "Visit: Columbus Zoo" };
const EASTON = { id: "TASK-3", lat: 40.0506, lng: -82.9154, label: "Visit: Easton" };
const UNPLACED = { id: "TASK-4", lat: null, lng: null, label: "Visit: no point" };

const SIZE = { clientWidth: 800, clientHeight: 600 };
const jsdomSize = Object.fromEntries(Object.keys(SIZE).map((key) => [key, Object.getOwnPropertyDescriptor(Element.prototype, key)]));

async function mountMap(props) {
	const wrapper = mount(MapPanel, { props, attachTo: document.body.appendChild(document.createElement("div")) });
	await flushPromises();
	return wrapper;
}

const pins = (wrapper) => wrapper.findAll(".leaflet-marker-icon:not(.marker-cluster)");
const titles = (wrapper) => pins(wrapper).map((pin) => pin.attributes("title")).sort();
const pinOf = (wrapper, label) => pins(wrapper).find((pin) => pin.attributes("title") === label);

beforeAll(async () => {
	for (const [key, value] of Object.entries(SIZE)) {
		Object.defineProperty(Element.prototype, key, { get: () => value, configurable: true });
	}

	window.L = L;
	addPlugins();
});

afterAll(() => {
	for (const [key, descriptor] of Object.entries(jsdomSize)) {
		Object.defineProperty(Element.prototype, key, descriptor);
	}
});

beforeEach(() => {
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

	it("loads Frappe's Leaflet when the page has none yet, then the plugins", async () => {
		const { markerClusterGroup, ExtraMarkers } = L;
		delete window.L;
		delete L.markerClusterGroup;
		delete L.ExtraMarkers;
		window.frappe.require.mockImplementation(async (assets) => {
			if (assets === PLUGINS) {
				Object.assign(L, { markerClusterGroup, ExtraMarkers });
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
});
