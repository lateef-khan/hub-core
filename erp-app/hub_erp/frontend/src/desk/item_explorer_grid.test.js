// License: MIT
// The Item Explorer's grid (hub_erp/public/js/item_explorer.bundle.js and ItemExplorer.vue), a Desk bundle, mounted as the
// Desk page mounts it. It is tested here because this package has Vue and its test tools; the grid's TanStack packages
// come from ../node_modules (`npm ci` in erp-app/hub_erp first).
import { flushPromises } from "@vue/test-utils";
import { expect, it, vi } from "vitest";

// What the bundle reads as it loads: the Desk's `frappe.provide`, and the `hub_erp.item_explorer` it adds to. The test sets
// the rest of `frappe` and `__`, which the bundle reads only when it runs. vi.hoisted runs this before the imports below.
vi.hoisted(() => {
	globalThis.hub_erp = { item_explorer: {} };
	globalThis.frappe = { provide: () => {} };
});

// The bundle is a static import, so it loads while the file loads, which has no time limit. An import in the test must
// load the bundle and all it imports (Vue, TanStack) in the test's 5 s, which is not sure while every test file of the run
// starts at once.
import "../../../hub_erp/public/js/item_explorer.bundle.js";
import { deskCalls } from "../shared/test-support.js";

// Desk's `__` (frappe/public/js/frappe/translate.js): a row with a context is found as `text:context`, and a text with no
// translation stays as it is. `rows` are the rows of the apps' translations files for the user's language.
function translator(rows) {
	const messages = Object.fromEntries(rows.map(([text, translated, context]) => [context ? `${text}:${context}` : text, translated]));
	return (text, _replace, context = null) => (context && messages[`${text}:${context}`]) || messages[text] || text;
}

// A machine: a top row of the grid with no BOM chosen, as `api.get_page` sends it.
const MACHINE = { key: "TM-100", kind: "machine", item_code: "TM-100", item_name: "Treadmill", has_children: 1, indent: 0 };

it("marks a machine with the pill BOM when an app renames the Item Explorer's BOM box with a translation row", async () => {
	// jsdom lays nothing out: the grid's scroll box gets a size, so the grid draws its rows.
	vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(400);
	vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(800);

	globalThis.__ = translator([["BOM", "Part List", "Item Explorer"]]);
	globalThis.frappe = {
		provide: () => {},
		...deskCalls(async () => ({ rows: [MACHINE], total: 1, next_start: null, max_page_length: 500 })),
		router: { slug: (doctype) => doctype.toLowerCase().replace(/ /g, "-") },
	};

	const host = document.body.appendChild(document.createElement("div"));
	hub_erp.item_explorer.mount(host, { columns: [{ fieldname: "item_code", label: "Item", fieldtype: "Link" }], filters: {} });
	await flushPromises();

	expect([...host.querySelectorAll(".pe-pill")].map((pill) => pill.textContent)).toEqual(["BOM"]);
});
