// License: MIT
import { describe, expect, it } from "vitest";

import { findDataCalls, isChecked } from "./data_calls.mjs";

const lines = (text) => findDataCalls(text).map((finding) => finding.line);

describe("the data call guard", () => {
	it("finds each direct call and own store, on its line", () => {
		const source = [
			"const a = frappe.xcall('hub_erp.x', {});",
			"frappe.call({ method: 'hub_erp.y' });",
			"frappe.db.get_value('BOM', name, 'item');",
			"const client = new QueryClient();",
			"fetch('/api/method/hub_erp.z');",
			"window.fetch(url);",
			"$.ajax({ url });",
		].join("\n");

		expect(lines(source)).toEqual([1, 2, 3, 4, 5, 6, 7]);
	});

	it("finds a call written over two lines on the line of `frappe`", () => {
		expect(lines("const x = 1;\nreturn frappe\n\t.xcall('hub_erp.x')\n\t.then(show);")).toEqual([2]);
	});

	it("does not take a comment, a string or another object's fetch for a call", () => {
		const source = [
			"// as the framework's frappe.call does",
			"/* new QueryClient() */",
			"const text = 'frappe.xcall';",
			"const doc = `fetch(${url})`;",
			"Promise.resolve(options.fetch(codes));",
			"hub_erp.data.read('Item', 'hub_erp.x');",
		].join("\n");

		expect(lines(source)).toEqual([]);
	});

	it("lets a call marked data-call-ok on its line or the line above stay", () => {
		const source = [
			"// data-call-ok: a file goes up as a form",
			"const response = await window.fetch(url, { body });",
			"frappe.call = wrap; // data-call-ok: wraps another app's calls",
			"frappe.xcall('hub_erp.x');",
		].join("\n");

		expect(lines(source)).toEqual([4]);
	});

	it("reads Hub Core's front-end code, and not the shared module, tests, libraries or built pages", () => {
		expect(isChecked("hub_erp/public/js/task.js")).toBe(true);
		expect(isChecked("hub_erp/hub_erp/page/item_explorer/item_explorer.js")).toBe(true);
		expect(isChecked("hub_erp/public/js/item_explorer/ItemExplorer.vue")).toBe(true);
		expect(isChecked("frontend/src/pages/field_service/lib/page_options.js")).toBe(true);

		expect(isChecked("hub_erp/public/js/data/call.js")).toBe(false);
		expect(isChecked("hub_erp/public/js/__tests__/task.test.js")).toBe(false);
		expect(isChecked("frontend/src/pages/field_service/lib/page_options.test.js")).toBe(false);
		expect(isChecked("hub_erp/public/js/lib/leaflet_heat/leaflet-heat.js")).toBe(false);
		expect(isChecked("hub_erp/public/frontend/field_service/field_service.js")).toBe(false);
		expect(isChecked("hub_erp/hub_erp/doctype/rma/rma.py")).toBe(false);
	});
});
