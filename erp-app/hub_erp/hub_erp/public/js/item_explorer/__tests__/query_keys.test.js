import { describe, expect, it } from "vitest";
import { hashKey } from "@tanstack/query-core";
import { childFilters, childrenKey, cleanFilters, isCompareKey, pageKey } from "../query_keys.js";

const same = (a, b) => expect(hashKey(a)).toBe(hashKey(b));
const different = (a, b) => expect(hashKey(a)).not.toBe(hashKey(b));

describe("pageKey", () => {
	it("is the same key for the same question, however it is written", () => {
		same(pageKey({ item_group: "", item_filters: [], columns: {} }, [], 100), pageKey({}, [], 100));
		same(pageKey({ columns: { item_name: "bolt" }, bom: "B" }, [], 100), pageKey({ bom: "B", columns: { item_name: " bolt " } }, [], 100));
		same(pageKey({ columns: { item_name: "  ", item_code: "" } }, [], 100), pageKey({}, [], 100));
	});

	it("is another key for another filter, sort or page size", () => {
		different(pageKey({ columns: { item_name: "bolt" } }, [], 100), pageKey({ columns: { item_name: "nut" } }, [], 100));
		different(pageKey({ columns: { item_name: "bolt" } }, [], 100), pageKey({ columns: { item_code: "bolt" } }, [], 100));
		different(pageKey({}, [], 100), pageKey({ item_filters: [["Item", "disabled", "=", 0]] }, [], 100));
		different(pageKey({}, [], 100), pageKey({}, [{ id: "item_name", desc: false }], 100));
		different(pageKey({}, [{ id: "item_name", desc: false }], 100), pageKey({}, [{ id: "item_name", desc: true }], 100));
		different(pageKey({}, [], 100), pageKey({}, [], 250));
	});
});

describe("cleanFilters", () => {
	it("drops blank values and keeps the rest", () => {
		expect(cleanFilters({ bom: "B", item_group: "", warehouse: null, item_filters: [], columns: { dyaco_no: "7", item_name: "" } })).toEqual({
			bom: "B",
			columns: { dyaco_no: "7" },
		});
	});
});

describe("childrenKey", () => {
	const node = { key: "item:M", bom: "" };

	it("ignores the filters that only choose top rows and the sort", () => {
		same(childrenKey(node, { columns: { item_name: "bolt" }, item_group: "Machines" }), childrenKey(node, {}));
	});

	it("changes with the warehouse and the Item filters, which reach inside a row", () => {
		different(childrenKey(node, { warehouse: "Stores - TC" }), childrenKey(node, {}));
		different(childrenKey(node, { item_filters: [["Item", "disabled", "=", 0]] }), childrenKey(node, {}));
	});

	it("changes with the row and its BOM", () => {
		different(childrenKey(node, {}), childrenKey({ key: "item:N", bom: "" }, {}));
		different(childrenKey({ key: "bom:B/line:1", bom: "BOM-A-001" }, {}), childrenKey({ key: "bom:B/line:1", bom: "BOM-A-002" }, {}));
	});

	it("changes with whether the row opens to its alternatives only", () => {
		different(childrenKey({ key: "bom:B/line:1", bom: "BOM-A-001", alternatives_only: true }, {}), childrenKey({ key: "bom:B/line:1", bom: "BOM-A-001" }, {}));
	});

	it("sends the two filters get_children reads", () => {
		const item_filters = [["Item", "disabled", "=", 0]];
		expect(childFilters({ warehouse: "Stores - TC", item_filters, item_group: "x", columns: { item_name: "x" } })).toEqual({ warehouse: "Stores - TC", item_filters });
		expect(childFilters({})).toEqual({ warehouse: "", item_filters: [] });
	});
});

describe("a compare", () => {
	const bom = { bom: "BOM-M-002", compare_with: "BOM-M-001" };

	it("is another question than the BOM alone", () => {
		different(pageKey({ bom: "BOM-M-002" }, [], 100), pageKey(bom, [], 100));
		different(pageKey(bom, [], 100), pageKey({ ...bom, compare_with: "BOM-M-000" }, [], 100));
	});

	it("is the same question whatever the sort, as it comes in its own order", () => {
		same(pageKey(bom, [], 100), pageKey(bom, [{ id: "item_name", desc: true }], 100));
	});

	it("means nothing without a BOM: Compare with is left out", () => {
		same(pageKey({ compare_with: "BOM-M-001" }, [], 100), pageKey({}, [], 100));
		expect(cleanFilters({ compare_with: "BOM-M-001" })).toEqual({});
	});

	it("still sorts the plain list of a BOM", () => {
		different(pageKey({ bom: "B" }, [], 100), pageKey({ bom: "B" }, [{ id: "item_name", desc: false }], 100));
	});
});

describe("isCompareKey", () => {
	it("is true only for the key of a compare", () => {
		expect(isCompareKey(pageKey({ bom: "B2", compare_with: "B1" }, [], 100))).toBe(true);
		expect(isCompareKey(pageKey({ bom: "B2" }, [], 100))).toBe(false);
		expect(isCompareKey(pageKey({ compare_with: "B1" }, [], 100))).toBe(false);
		expect(isCompareKey(undefined)).toBe(false);
	});
});
