import { describe, expect, it } from "vitest";
import { hashKey } from "@tanstack/query-core";
import { cleanFilters, pageKey, startSorting, toColumns } from "../grid_keys.js";

describe("toColumns", () => {
	const [name, estimate, prefixes] = toColumns([
		{ fieldname: "supplier_name", label: "Contractor", fieldtype: "Link", options: "Supplier", width: 220, filterable: true, sortable: true },
		{ fieldname: "estimate", label: "Estimate", fieldtype: "Currency", width: 110, sortable: true },
		{ fieldname: "postal_code_prefixes", label: "Postal Code Prefixes", fieldtype: "Data", filterable: true },
	]);

	it("keeps what the server says a column can do", () => {
		expect([name.sortable, name.filterable]).toEqual([true, true]);
		expect([estimate.sortable, estimate.filterable, estimate.numeric]).toEqual([true, false, true]);
		expect([prefixes.sortable, prefixes.size]).toEqual([false, 120]);
	});
});

describe("pageKey", () => {
	it("is the same question for blank filters and no filters", () => {
		const blank = { postal_code: " ", territory: "", item_code: null, area_only: 0, columns: { supplier_name: "" } };
		expect(hashKey(pageKey(blank, [], 100))).toBe(hashKey(pageKey({}, [], 100)));
	});

	it("is another question for another filter, sort or page size", () => {
		const base = hashKey(pageKey({ postal_code: "78704" }, [], 100));
		expect(hashKey(pageKey({ postal_code: "78705" }, [], 100))).not.toBe(base);
		expect(hashKey(pageKey({ postal_code: "78704" }, [{ id: "estimate", desc: false }], 100))).not.toBe(base);
		expect(hashKey(pageKey({ postal_code: "78704" }, [], 50))).not.toBe(base);
	});

	it("trims the text filters", () => {
		expect(cleanFilters({ postal_code: " 78704 ", columns: { supplier_name: " fix " } })).toEqual({
			postal_code: "78704",
			columns: { supplier_name: "fix" },
		});
	});
});

describe("startSorting", () => {
	const SHOWN = ["supplier_name", "distance", "estimate"];
	const NEAREST_FIRST = [{ id: "distance", desc: false }];

	it("sorts by distance, nearest first, from a typed Near place or from the visit", () => {
		expect(startSorting({ near: "1 Science Way" }, SHOWN)).toEqual(NEAREST_FIRST);
		expect(startSorting({ task: "TASK-1" }, SHOWN)).toEqual(NEAREST_FIRST);
	});

	it("keeps the ranking with no place to measure from", () => {
		expect(startSorting({ near: "  ", postal_code: "43215" }, SHOWN)).toEqual([]);
	});

	it("keeps the ranking when the Distance column is hidden, as a hidden column never sorts", () => {
		expect(startSorting({ near: "1 Science Way" }, ["supplier_name", "estimate"])).toEqual([]);
	});
});
