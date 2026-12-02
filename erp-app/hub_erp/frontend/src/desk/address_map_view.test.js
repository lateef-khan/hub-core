// License: MIT
// The framework's Map view of a DocType whose place is a Link to an Address (hub_erp/public/js/address_map_view.bundle.js), as the
// List Client Script of Map Settings turns it on, with a map as the framework's Map view makes it (`setup_map` in
// frappe/public/js/frappe/views/map/map_view.js) and the points as `get_points` sends them.
import { flushPromises } from "@vue/test-utils";
import L from "leaflet";
import { afterAll, beforeAll, expect, it, vi } from "vitest";

import { addLeafletPlugins } from "./leaflet_plugins.js";

const SIZE = { clientWidth: 800, clientHeight: 600 };
const jsdomSize = Object.fromEntries(Object.keys(SIZE).map((key) => [key, Object.getOwnPropertyDescriptor(Element.prototype, key)]));

// Two of the lab's visits (the maps design, section 5.1).
const POINTS = [
	{ name: "TASK-1", latitude: 40.0016458, longitude: -83.0197374, label: "Ohio Stadium" },
	{ name: "TASK-2", latitude: 39.9596528, longitude: -83.0066678, label: "COSI" },
];

beforeAll(async () => {
	for (const [key, value] of Object.entries(SIZE)) {
		Object.defineProperty(Element.prototype, key, { get: () => value, configurable: true });
	}

	window.L = L;
	addLeafletPlugins();
	window.__ = (text) => text;
	// The one door to the server (hub_data.bundle.js), which Desk loads before this bundle.
	window.hub_erp = { data: { read: vi.fn(async () => POINTS) } };
	window.frappe = {
		provide: (name) => name.split(".").reduce((parent, key) => (parent[key] = parent[key] || {}), window),
		listview_settings: {},
		utils: { escape_html: (text) => text, get_form_link: (doctype, name) => `<a>${name}</a>` },
	};
	await import("../../../hub_erp/public/js/address_map_view.bundle.js");
});

afterAll(() => {
	for (const [key, descriptor] of Object.entries(jsdomSize)) {
		Object.defineProperty(Element.prototype, key, descriptor);
	}
});

it("draws the visits on the page at the points of their Addresses, with a Heat box", async () => {
	hub_erp.maps.address_map_view("Task");
	const host = document.body.appendChild(document.createElement("div"));
	const map = L.map(host).setView([19.08, 72.8961], 13);
	L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png").addTo(map);
	const listview = { view_name: "Map", data: [{ name: "TASK-1" }, { name: "TASK-2" }], map };

	frappe.listview_settings.Task.refresh(listview);
	await flushPromises();

	expect(hub_erp.data.read).toHaveBeenCalledWith("Task", "hub_erp.maps.map_view.get_points", { doctype: "Task", names: ["TASK-1", "TASK-2"] });
	const titles = [...host.querySelectorAll(".leaflet-marker-icon")].map((pin) => pin.getAttribute("aria-label")).sort();
	expect(titles).toEqual(["COSI", "Ohio Stadium"]);
	expect(host.querySelector(".leaflet-control-layers-overlays").textContent.trim()).toBe("Heat");
});
