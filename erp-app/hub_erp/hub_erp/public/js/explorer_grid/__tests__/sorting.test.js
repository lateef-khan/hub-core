import { describe, expect, it } from "vitest";
import { sortArgs } from "../sorting.js";

describe("sortArgs", () => {
	it("names the column and the direction the server takes", () => {
		expect(sortArgs([{ id: "item_group", desc: true }])).toEqual({ sort_by: "item_group", sort_order: "desc" });
		expect(sortArgs([{ id: "item_code", desc: false }])).toEqual({ sort_by: "item_code", sort_order: "asc" });
	});

	it("sends no sort when none is chosen", () => {
		expect(sortArgs([])).toEqual({});
	});
});
