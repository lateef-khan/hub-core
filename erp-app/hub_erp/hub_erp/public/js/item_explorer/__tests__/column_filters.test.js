import { describe, expect, it } from "vitest";
import { lineOnlyLabels } from "../column_filters.js";

describe("lineOnlyLabels", () => {
	const columns = [
		{ id: "item_code", header: "Item", filterable: true },
		{ id: "item_name", header: "Item Name", filterable: true },
		{ id: "dyaco_no", header: "Dyaco No.", filterable: true },
		{ id: "stock", header: "Stock", filterable: false },
	];

	it("names the headings of the BOM Item fields that have text under them", () => {
		expect(lineOnlyLabels({ item_code: "BO", dyaco_no: "7" }, columns)).toEqual(["Dyaco No."]);
	});

	it("names none when the text is under Item or Item Name only, which list Items with no BOM", () => {
		expect(lineOnlyLabels({ item_code: "BO", item_name: "bolt" }, columns)).toEqual([]);
		expect(lineOnlyLabels({ dyaco_no: "  " }, columns)).toEqual([]);
	});
});
