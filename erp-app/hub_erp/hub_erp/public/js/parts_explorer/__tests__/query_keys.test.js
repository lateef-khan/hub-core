import { describe, expect, it } from "vitest";
import { hashKey } from "@tanstack/query-core";
import { childFilters, childrenKey, cleanFilters, pageKey, sortArgs } from "../query_keys.js";

const same = (a, b) => expect(hashKey(a)).toBe(hashKey(b));
const different = (a, b) => expect(hashKey(a)).not.toBe(hashKey(b));

describe("pageKey", () => {
	it("is the same key for the same question, however it is written", () => {
		same(pageKey({ search: "", item_group: "", show_disabled: 0 }, [], 100), pageKey({}, [], 100));
		same(pageKey({ search: "bolt", bom: "B" }, [], 100), pageKey({ bom: "B", search: " bolt " }, [], 100));
	});

	it("is another key for another filter, sort or page size", () => {
		different(pageKey({ search: "bolt" }, [], 100), pageKey({ search: "nut" }, [], 100));
		different(pageKey({}, [], 100), pageKey({ show_disabled: 1 }, [], 100));
		different(pageKey({}, [], 100), pageKey({}, [{ id: "item_name", desc: false }], 100));
		different(pageKey({}, [{ id: "item_name", desc: false }], 100), pageKey({}, [{ id: "item_name", desc: true }], 100));
		different(pageKey({}, [], 100), pageKey({}, [], 250));
	});
});

describe("cleanFilters", () => {
	it("drops blank values and keeps the rest", () => {
		expect(cleanFilters({ bom: "B", search: "", warehouse: null, show_disabled: 0, dyaco_no: "7" })).toEqual({
			bom: "B",
			dyaco_no: "7",
		});
	});
});

describe("sortArgs", () => {
	it("names the column and the direction the server takes", () => {
		expect(sortArgs([{ id: "item_group", desc: true }])).toEqual({ sort_by: "item_group", sort_order: "desc" });
		expect(sortArgs([{ id: "item_code", desc: false }])).toEqual({ sort_by: "item_code", sort_order: "asc" });
	});

	it("sends no sort when none is chosen", () => {
		expect(sortArgs([])).toEqual({});
	});
});

describe("childrenKey", () => {
	const node = { key: "item:M", bom: "" };

	it("ignores the filters that only choose top rows and the sort", () => {
		same(childrenKey(node, { search: "bolt", item_group: "Machines" }), childrenKey(node, {}));
	});

	it("changes with the warehouse and Show disabled, which reach inside a row", () => {
		different(childrenKey(node, { warehouse: "Stores - TC" }), childrenKey(node, {}));
		different(childrenKey(node, { show_disabled: 1 }), childrenKey(node, {}));
	});

	it("changes with the row and its BOM", () => {
		different(childrenKey(node, {}), childrenKey({ key: "item:N", bom: "" }, {}));
		different(childrenKey({ key: "bom:B/line:1", bom: "BOM-A-001" }, {}), childrenKey({ key: "bom:B/line:1", bom: "BOM-A-002" }, {}));
	});

	it("sends the two filters get_children reads", () => {
		expect(childFilters({ warehouse: "Stores - TC", show_disabled: 1, search: "x" })).toEqual({ warehouse: "Stores - TC", show_disabled: 1 });
		expect(childFilters({})).toEqual({ warehouse: "", show_disabled: 0 });
	});
});
