import { describe, expect, it } from "vitest";
import { numberText, toColumns, visibleColumns } from "../columns.js";

describe("toColumns", () => {
	const found = toColumns([
		{ fieldname: "item_code", label: "Item", fieldtype: "Link", width: 160, options: "Item" },
		{ fieldname: "item_name", label: "Item Name", fieldtype: "Data", width: 220 },
		{ fieldname: "uom", label: "UOM", fieldtype: "Link", width: 80, options: "UOM" },
		{ fieldname: "stock", label: "Stock", fieldtype: "Float", width: 90 },
		{ fieldname: "dyaco_no", label: "Dyaco No.", fieldtype: "Data", filterable: true },
		{ fieldname: "price_a1", label: "Dealer", fieldtype: "Currency", currency: "USD" },
		{ fieldname: "attachments", label: "Attachments", fieldtype: "Attachments" },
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

	it("puts a box under the heading of the columns the server marks, and only those", () => {
		expect(found.filter((column) => column.filterable).map((column) => column.id)).toEqual(["dyaco_no"]);
	});

	it("carries the currency of a money column and right-aligns it", () => {
		expect(byId.price_a1.currency).toBe("USD");
		expect(byId.price_a1.numeric).toBe(true);
		expect(byId.stock.currency).toBe("");
	});

	it("does not right-align the Attachments column", () => {
		expect(byId.attachments.numeric).toBe(false);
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

describe("visibleColumns", () => {
	const columns = toColumns([
		{ fieldname: "change", label: "Change", fieldtype: "Data", width: 100 },
		{ fieldname: "item_code", label: "Item", fieldtype: "Link", width: 160 },
	]);

	it("has the Change column only in a compare, and then first", () => {
		expect(visibleColumns(columns, true).map((column) => column.id)).toEqual(["change", "item_code"]);
		expect(visibleColumns(columns, false).map((column) => column.id)).toEqual(["item_code"]);
	});

	it("makes Qty wider only in a compare, where a changed Qty reads old → new", () => {
		const withQty = toColumns([
			{ fieldname: "change", label: "Change", fieldtype: "Data", width: 100 },
			{ fieldname: "qty", label: "Qty", fieldtype: "Float", width: 80 },
		]);
		const qtyWidth = (comparing) => visibleColumns(withQty, comparing).find((column) => column.id === "qty").size;
		expect(qtyWidth(false)).toBe(80);
		expect(qtyWidth(true)).toBe(130);
	});

	it("does not let the user sort by Change", () => {
		expect(columns[0].sortable).toBe(false);
	});
});
