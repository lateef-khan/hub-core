import { describe, expect, it } from "vitest";
import { numberText, toColumns } from "../columns.js";

describe("toColumns", () => {
	const found = toColumns([
		{ fieldname: "item_code", label: "Item", fieldtype: "Link", width: 160, options: "Item" },
		{ fieldname: "item_name", label: "Item Name", fieldtype: "Data", width: 220 },
		{ fieldname: "uom", label: "UOM", fieldtype: "Link", width: 80, options: "UOM" },
		{ fieldname: "stock", label: "Stock", fieldtype: "Float", width: 90 },
		{ fieldname: "dyaco_no", label: "Dyaco No.", fieldtype: "Data" },
	]);
	const byId = Object.fromEntries(found.map((column) => [column.id, column]));

	it("lets the user sort the Item's own columns, the ones the server can sort", () => {
		expect(found.filter((column) => column.sortable).map((column) => column.id)).toEqual(["item_code", "item_name"]);
		expect(byId.uom.sortable).toBe(false);
		expect(byId.stock.sortable).toBe(false);
	});

	it("right-aligns the numbers", () => {
		expect(byId.stock.numeric).toBe(true);
		expect(byId.item_name.numeric).toBe(false);
	});

	it("gives a column a width even when the server names none", () => {
		expect(byId.dyaco_no.size).toBeGreaterThan(0);
	});
});

describe("numberText", () => {
	it("drops trailing zeros and keeps up to three decimals", () => {
		expect(numberText(12)).toBe("12");
		expect(numberText(2.5)).toBe("2.5");
		expect(numberText(0.12345)).toBe("0.123");
	});

	it("is blank for no value", () => {
		expect(numberText(null)).toBe("");
		expect(numberText("")).toBe("");
	});
});
