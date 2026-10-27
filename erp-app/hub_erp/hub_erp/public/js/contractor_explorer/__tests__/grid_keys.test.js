import { describe, expect, it } from "vitest";
import { hashKey } from "@tanstack/query-core";
import { cleanFilters, pageKey, toColumns } from "../grid_keys.js";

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
