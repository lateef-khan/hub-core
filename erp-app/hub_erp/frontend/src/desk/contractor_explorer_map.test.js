// License: MIT
// The Contractor Explorer's map and Distance column (hub_erp/public/js/contractor_explorer.bundle.js), mounted as the Desk
// page and the Book visit dialog mount it, with the server's page as `find_contractors` sends it. The distances are the
// lab's (the maps design, section 5.1): the four offices of Lab Contractor from COSI, the visit's place.
import { flushPromises } from "@vue/test-utils";
import L from "leaflet";
import { afterAll, afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest";

// What the bundle reads as it loads: the translate function, and the Desk's `frappe.provide` for the `hub_erp` it adds to.
// vi.hoisted runs this before the imports below.
vi.hoisted(() => {
	globalThis.__ = (text, replace) => text.replace(/\{(\d+)\}/g, (_match, index) => replace[index]);
	globalThis.hub_erp = { contractor_explorer: {} };
	globalThis.frappe = { provide: () => {} };
});

// The bundle is a static import, so it loads while the file loads, which has no time limit. An import in beforeAll must
// load the bundle and all it imports in the hook's 10 s, and while every test file of the run starts at once, that load
// took more than 10 s on the CI runner.
import "../../../hub_erp/public/js/contractor_explorer.bundle.js";
import { sharedClient } from "../../../hub_erp/public/js/data/store.js";
import { deskCalls } from "../shared/test-support.js";
import { addLeafletPlugins } from "./leaflet_plugins.js";

const COSI = { lat: 39.9596528, lng: -83.0066678 };
const SOUTH = { key: "LC-S", supplier: "LC-S", supplier_name: "Lab Contractor South", lat: 39.881998, lng: -83.093899, distance: 11.4 };
const WEST = { key: "LC-W", supplier: "LC-W", supplier_name: "Lab Contractor West", lat: 40.0729937, lng: -83.1298753, distance: 16.4 };
const UNPLACED = { key: "LC-X", supplier: "LC-X", supplier_name: "No Office Contractor", lat: null, lng: null, distance: null };
const COLUMNS = [
	{ fieldname: "supplier_name", label: "Contractor", fieldtype: "Data" },
	{ fieldname: "distance", label: "Distance", fieldtype: "Float", sortable: 1 },
];

const SIZE = { clientWidth: 800, clientHeight: 600 };
const jsdomSize = Object.fromEntries(Object.keys(SIZE).map((key) => [key, Object.getOwnPropertyDescriptor(Element.prototype, key)]));

// jsdom has no layout, so a test sets the width every element reports and tells the grid it changed.
const resizeWatchers = new Set();
globalThis.ResizeObserver = class {
	constructor(callback) {
		this.callback = callback;
	}
	observe() {
		resizeWatchers.add(this);
	}
	unobserve() {
		resizeWatchers.delete(this);
	}
	disconnect() {
		resizeWatchers.delete(this);
	}
};

async function resizeTo(width) {
	SIZE.clientWidth = width;
	resizeWatchers.forEach((watcher) => watcher.callback([]));
	await flushPromises();
}

function page(extra) {
	return { rows: [SOUTH, WEST, UNPLACED], total: 3, next_start: null, max_page_length: 500, hours: 1, group: "Contractors", distance_unit: "km", ...extra };
}

// The server of the grid's calls; a test may change it after the grid is up.
let server = vi.fn();

async function mountExplorer(answer, options = {}) {
	server = vi.fn(async () => answer);
	const host = document.body.appendChild(document.createElement("div"));
	const grid = hub_erp.contractor_explorer.mount(host, { columns: options.columns || COLUMNS, filters: options.filters || {}, pickable: !!options.pickable });
	await flushPromises();
	await flushPromises();
	return { host, grid };
}

const pinTitles = (host) => [...host.querySelectorAll(".leaflet-marker-icon:not(.marker-cluster)")].map((pin) => pin.getAttribute("aria-label")).sort();
const pinOf = (host, title) => [...host.querySelectorAll(".leaflet-marker-icon")].find((pin) => pin.getAttribute("aria-label") === title);
const rowOf = (host, name) => [...host.querySelectorAll(".pe-tr")].find((row) => row.textContent.includes(name));
const status = (host) => host.querySelector(".pe-status").textContent.trim();

beforeAll(() => {
	for (const key of Object.keys(SIZE)) {
		Object.defineProperty(Element.prototype, key, { get: () => SIZE[key], configurable: true });
	}

	window.L = L;
	addLeafletPlugins();
});

afterAll(() => {
	for (const [key, descriptor] of Object.entries(jsdomSize)) {
		Object.defineProperty(Element.prototype, key, descriptor);
	}
});

beforeEach(() => {
	window.frappe = {
		provide: () => {},
		...deskCalls((method, args) => server(method, args)),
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
	SIZE.clientWidth = 800;
	resizeWatchers.clear();
	document.body.innerHTML = "";
	localStorage.clear();
	// The page's one store outlives a grid, as on a Desk page: each test starts with nothing kept.
	sharedClient().clear();
});

it("shows each contractor's distance in the unit of Geolocation Settings, and a blank one for a contractor with no office point", async () => {
	const { host } = await mountExplorer(page({ origin: COSI, near_found: null, distance_unit: "mi" }));

	expect(rowOf(host, "Lab Contractor South").textContent).toContain("11.4 mi");
	expect(rowOf(host, "No Office Contractor").textContent).not.toContain("mi");
});

it("puts the visit and each contractor office that has a point on the map, with its distance", async () => {
	const { host } = await mountExplorer(page({ origin: COSI }), { filters: { task: "TASK-1" } });

	expect(pinTitles(host)).toEqual(["Lab Contractor South · 11.4 km", "Lab Contractor West · 16.4 km", "The visit"]);
	expect(pinOf(host, "The visit").classList).toContain("extra-marker-circle-orange-dark");
	expect(status(host)).toContain("distance from the visit");
	expect(host.querySelector(".leaflet-control-layers-overlays").textContent.trim()).toBe("Heat");
});

it("names the typed Near place on its pin and in the line above the grid", async () => {
	const { host } = await mountExplorer(page({ origin: COSI, near_found: true }), { filters: { near: "1 Science Way" } });

	expect(pinTitles(host)).toContain("1 Science Way");
	expect(status(host)).toContain("distance from 1 Science Way");
});

it("says when the typed Near place is not on the map", async () => {
	const rows = [SOUTH, WEST].map((row) => ({ ...row, distance: null }));

	const { host } = await mountExplorer(page({ rows, total: 2, origin: null, near_found: false }), { filters: { near: "Nowhere Street" } });

	expect(status(host)).toBe("Nowhere Street was not found on the map, so there are no distances · 2 contractors");
	expect(pinTitles(host)).toEqual(["Lab Contractor South", "Lab Contractor West"]);
});

it("marks a contractor's row when its pin is clicked, and picks it in the Book visit dialog", async () => {
	const { host, grid } = await mountExplorer(page({ origin: COSI }), { pickable: true });

	pinOf(host, "Lab Contractor West · 16.4 km").dispatchEvent(new MouseEvent("click", { bubbles: true }));
	await flushPromises();

	expect(rowOf(host, "Lab Contractor West").classList).toContain("ce-focus");
	expect(grid.picked().supplier).toBe("LC-W");
});

it("lights a contractor's pin while the mouse is on its row, and marks its row while the mouse is on its pin", async () => {
	const { host } = await mountExplorer(page({ origin: COSI }));

	rowOf(host, "Lab Contractor West").dispatchEvent(new MouseEvent("mouseenter"));
	await flushPromises();
	expect(pinOf(host, "Lab Contractor West · 16.4 km").classList).toContain("extra-marker-circle-red");

	rowOf(host, "Lab Contractor West").dispatchEvent(new MouseEvent("mouseleave"));
	pinOf(host, "Lab Contractor South · 11.4 km").dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
	await flushPromises();
	expect(rowOf(host, "Lab Contractor South").classList).toContain("ce-hover");
	expect(pinOf(host, "Lab Contractor West · 16.4 km").classList).toContain("extra-marker-circle-blue");
});

it("draws no map when no row and no Near place has a point", async () => {
	const rows = [UNPLACED];

	const { host } = await mountExplorer(page({ rows, total: 1, origin: null }));

	expect(host.querySelector(".hub-map")).toBeNull();
});

const buttonOf = (host, text) => [...host.querySelectorAll("button")].find((button) => button.textContent.trim().startsWith(text));
const headings = (host) => [...host.querySelectorAll(".pe-hrow:first-child .pe-th")].map((cell) => cell.textContent.trim());

async function click(button) {
	button.dispatchEvent(new MouseEvent("click", { bubbles: true }));
	await flushPromises();
}

it("hides the map from the toolbar, and brings it back", async () => {
	const { host } = await mountExplorer(page({ origin: COSI }));

	await click(buttonOf(host, "Hide map"));
	expect(host.querySelector(".hub-map")).toBeNull();

	await click(buttonOf(host, "Show map"));
	expect(host.querySelector(".hub-map")).not.toBeNull();
});

it("starts with the map hidden when the office hid it last time, and shows it when what was saved is unreadable", async () => {
	const first = await mountExplorer(page({ origin: COSI }));
	await click(buttonOf(first.host, "Hide map"));
	first.grid.destroy();

	const again = await mountExplorer(page({ origin: COSI }));
	expect(again.host.querySelector(".hub-map")).toBeNull();
	expect(buttonOf(again.host, "Show map")).toBeDefined();
	again.grid.destroy();

	localStorage.setItem("hub_erp.contractor_explorer.layout", "{not json");
	const broken = await mountExplorer(page({ origin: COSI }));
	expect(broken.host.querySelector(".hub-map")).not.toBeNull();
});

it("hides a column from the Columns menu, keeps the Contractor column, and remembers the choice", async () => {
	const first = await mountExplorer(page({ origin: COSI }));
	expect(headings(first.host)).toEqual(["Contractor", "Distance"]);

	await click(buttonOf(first.host, "Columns"));
	const choice = (host, label) => [...host.querySelectorAll(".ce-column-choice")].find((item) => item.textContent.trim() === label).querySelector("input");
	expect(choice(first.host, "Contractor").disabled).toBe(true);

	await click(choice(first.host, "Distance"));
	expect(headings(first.host)).toEqual(["Contractor"]);
	expect(rowOf(first.host, "Lab Contractor South").textContent).not.toContain("km");
	first.grid.destroy();

	const again = await mountExplorer(page({ origin: COSI }));
	expect(headings(again.host)).toEqual(["Contractor"]);
});

it("drops a column's filter text and sort when the Columns menu hides it, so a hidden column never filters or sorts the list", async () => {
	const columns = [...COLUMNS, { fieldname: "territories", label: "Territories", fieldtype: "Data", filterable: 1 }];
	const { host } = await mountExplorer(page({ origin: COSI }), { columns });
	server = vi.fn(async (_method, { filters, sort_by }) => {
		const kept = filters.columns ? [SOUTH, WEST] : [SOUTH, WEST, UNPLACED];
		const rows = sort_by ? [...kept].reverse() : kept;
		return page({ origin: COSI, rows, total: rows.length });
	});
	const names = () => [...host.querySelectorAll(".pe-tr")].map((row) => row.querySelector(".pe-td").textContent.trim());

	const box = host.querySelector('input[aria-label="Filter Territories"]');
	box.value = "Ohio";
	box.dispatchEvent(new Event("input"));
	box.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
	await click([...host.querySelectorAll(".pe-th")].find((cell) => cell.textContent.trim().startsWith("Distance")));
	expect(names()).toEqual(["Lab Contractor West", "Lab Contractor South"]);

	await click(buttonOf(host, "Columns"));
	const choice = (label) => [...host.querySelectorAll(".ce-column-choice")].find((item) => item.textContent.trim() === label).querySelector("input");
	await click(choice("Territories"));
	await click(choice("Distance"));

	expect(headings(host)).toEqual(["Contractor"]);
	expect(names()).toEqual(["Lab Contractor South", "Lab Contractor West", "No Office Contractor"]);
});

it("keeps the dialog's own columns and has no toolbar in the Book visit dialog, at any width", async () => {
	const { host } = await mountExplorer(page({ origin: COSI }), { pickable: true });

	expect(host.querySelector(".hub-map")).not.toBeNull();
	expect(buttonOf(host, "Hide map")).toBeUndefined();
	expect(buttonOf(host, "Columns")).toBeUndefined();

	await resizeTo(1200);
	expect(buttonOf(host, "Hide map")).toBeUndefined();
	expect(buttonOf(host, "Columns")).toBeUndefined();
});

const mapBesideList = (host) => host.querySelector(".ce").classList.contains("ce-side");

it("puts the map above the list when the Desk page is narrow, and beside it when it is wide", async () => {
	const { host } = await mountExplorer(page({ origin: COSI }));
	expect(mapBesideList(host)).toBe(false);

	await resizeTo(1200);
	expect(mapBesideList(host)).toBe(true);

	await resizeTo(800);
	expect(mapBesideList(host)).toBe(false);
});

it("puts the map beside the list when the Book visit dialog is wide, and above it when it is narrow", async () => {
	SIZE.clientWidth = 1200;
	const { host } = await mountExplorer(page({ origin: COSI }), { pickable: true });
	expect(mapBesideList(host)).toBe(true);

	await resizeTo(800);
	expect(mapBesideList(host)).toBe(false);
});

it("keeps the Hide map button, the Columns menu and the hover link between a row and its pin in both layouts of the Desk page", async () => {
	const { host } = await mountExplorer(page({ origin: COSI }));

	for (const width of [800, 1200]) {
		await resizeTo(width);
		expect(buttonOf(host, "Columns")).toBeDefined();

		await click(buttonOf(host, "Hide map"));
		expect(host.querySelector(".hub-map")).toBeNull();
		await click(buttonOf(host, "Show map"));
		expect(host.querySelector(".hub-map")).not.toBeNull();

		rowOf(host, "Lab Contractor West").dispatchEvent(new MouseEvent("mouseenter"));
		await flushPromises();
		expect(pinOf(host, "Lab Contractor West · 16.4 km").classList).toContain("extra-marker-circle-red");
		rowOf(host, "Lab Contractor West").dispatchEvent(new MouseEvent("mouseleave"));
		await flushPromises();
	}
});

const sortOf = (call) => ({ sort_by: call[1].sort_by, sort_order: call[1].sort_order });
const NEAREST_FIRST = { sort_by: "distance", sort_order: "asc" };
const RANKED = { sort_by: undefined, sort_order: undefined };

it("lists the nearest first when a Near place is typed, says so, and goes back to the ranking in one click", async () => {
	const { host } = await mountExplorer(page({ origin: COSI, near_found: true }), { filters: { near: "1 Science Way" } });

	expect(sortOf(server.mock.calls.at(-1))).toEqual(NEAREST_FIRST);
	expect(status(host)).toContain("sorted by distance from 1 Science Way, nearest first");
	expect(headings(host)).toEqual(["Contractor", "Distance↑"]);

	await click(buttonOf(host, "Rank by the rule"));

	expect(sortOf(server.mock.calls.at(-1))).toEqual(RANKED);
	expect(status(host)).toContain("ranked by");
	expect(headings(host)).toEqual(["Contractor", "Distance"]);
});

it("lists the nearest first again when another Near place is typed after the ranking was chosen", async () => {
	const { host, grid } = await mountExplorer(page({ origin: COSI, near_found: true }), { filters: { near: "1 Science Way" } });
	await click(buttonOf(host, "Rank by the rule"));

	grid.store.filters = { near: "Easton" };
	await flushPromises();

	expect(sortOf(server.mock.calls.at(-1))).toEqual(NEAREST_FIRST);
});

it("lists the nearest first in the Book visit dialog too", async () => {
	const { host } = await mountExplorer(page({ origin: COSI }), { pickable: true, filters: { task: "TASK-1" } });

	expect(sortOf(server.mock.calls.at(-1))).toEqual(NEAREST_FIRST);
	expect(status(host)).toContain("sorted by distance from the visit, nearest first");
});

it("centres the map on the visit and zooms to its contractors", async () => {
	const fit = vi.spyOn(L.Map.prototype, "fitBounds");

	await mountExplorer(page({ origin: COSI }), { pickable: true, filters: { task: "TASK-1" } });

	// COSI ± the farthest office each way, worked by hand: Lab Contractor West, 0.1133409° north and 0.1232075° west.
	const [[south, west], [north, east]] = fit.mock.calls.at(-1)[0];
	expect([south, west, north, east].map((value) => value.toFixed(7))).toEqual(["39.8463119", "-83.1298753", "40.0729937", "-82.8834603"]);
	fit.mockRestore();
});
