// The map the Field Service page and the Contractor Explorer share (hub_erp/public/js/map/MapPanel.vue), as a caller uses
// it, drawn by Leaflet 1.2.0, the version Frappe ships. jsdom lays nothing out, so each test gives the map its size.
import { flushPromises, mount } from "@vue/test-utils";
import L from "leaflet";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MapPanel } from "../shared/map.js";

// Three of the lab's visits (the maps design, section 5.1) and one whose Address has no point.
const STADIUM = { id: "TASK-1", lat: 40.0016458, lng: -83.0197374, label: "Visit: Ohio Stadium" };
const ZOO = { id: "TASK-2", lat: 40.1562, lng: -83.1179, label: "Visit: Columbus Zoo" };
const EASTON = { id: "TASK-3", lat: 40.0506, lng: -82.9154, label: "Visit: Easton" };
const UNPLACED = { id: "TASK-4", lat: null, lng: null, label: "Visit: no point" };

function sized() {
	const host = document.body.appendChild(document.createElement("div"));
	Object.defineProperty(host, "clientWidth", { value: 800, configurable: true });
	Object.defineProperty(host, "clientHeight", { value: 600, configurable: true });
	return host;
}

async function mountMap(props) {
	const wrapper = mount(MapPanel, { props, attachTo: sized() });
	await flushPromises();
	return wrapper;
}

const pins = (wrapper) => wrapper.findAll(".leaflet-marker-icon");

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

		expect(pins(wrapper)).toHaveLength(3);
		expect(pins(wrapper).map((pin) => pin.attributes("title"))).toEqual([
			"Visit: Ohio Stadium",
			"Visit: Columbus Zoo",
			"Visit: Easton",
		]);
	});

	it("reports the point whose pin is clicked", async () => {
		const wrapper = await mountMap({ points: [STADIUM, ZOO] });

		await pins(wrapper)[1].trigger("click");

		expect(wrapper.emitted("pick")).toEqual([["TASK-2"]]);
	});

	it("draws the new points when the caller's points change", async () => {
		const wrapper = await mountMap({ points: [STADIUM, ZOO] });

		await wrapper.setProps({ points: [EASTON] });

		expect(pins(wrapper).map((pin) => pin.attributes("title"))).toEqual(["Visit: Easton"]);
	});

	it("loads Frappe's Leaflet when the page has none yet", async () => {
		delete window.L;
		window.frappe.require.mockImplementation(async () => {
			window.L = L;
		});

		const wrapper = await mountMap({ points: [STADIUM] });

		expect(window.frappe.require).toHaveBeenCalledWith(["leaflet.bundle.js", "leaflet.bundle.css"]);
		expect(pins(wrapper)).toHaveLength(1);
	});
});
