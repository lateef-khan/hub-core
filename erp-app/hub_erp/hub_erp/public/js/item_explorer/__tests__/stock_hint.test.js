import { describe, expect, it } from "vitest";
import { hintCounts, pickHint, pickHintText, rowHint, rowHintText } from "../stock_hint.js";

// BOLT has an alternative, BOLT-SS, in the ERP's Item Alternative. Available is Stock - Reserved.
const z1 = { item_code: "BOLT-SS", item_name: "BOLT-SS name", stock_uom: "Nos", available: 12 };
const z9 = { item_code: "BOLT-ZN", item_name: "BOLT-ZN name", stock_uom: "Nos", available: 2 };
const row = (extra) => ({ kind: "line", item_code: "BOLT", stock_qty: 1, available: 0, alternatives_in_stock: [z1], ...extra });
const pick = (extra) => ({ item_code: "BOLT", qty: 1, stock_uom: "Nos", available: 0, alternatives: [z1], ...extra });

describe("rowHint", () => {
	it("points to an alternative with free stock when the part has too little for its line", () => {
		expect(rowHint(row())).toEqual({ alternative: z1, available: 0 });
		expect(rowHint(row({ stock_qty: 4, available: 3 }))).toEqual({ alternative: z1, available: 3 });
	});

	it("is nothing when the part has enough, has no alternative in stock, or is an alternative itself", () => {
		expect(rowHint(row({ available: 1 }))).toBe(null);
		expect(rowHint(row({ alternatives_in_stock: [] }))).toBe(null);
		expect(rowHint(row({ kind: "alternative", alternatives_in_stock: [] }))).toBe(null);
	});

	it("points to an alternative in the row's UOM before one with more stock in another UOM", () => {
		const box = { item_code: "BOLT-BX", item_name: "BOLT-BX name", stock_uom: "Box", available: 20 };
		const nos = { item_code: "BOLT-ZN", item_name: "BOLT-ZN name", stock_uom: "Nos", available: 10 };
		expect(rowHint(row({ stock_qty: 4, stock_uom: "Nos", alternatives_in_stock: [box, nos] }))).toEqual({
			alternative: nos,
			available: 0,
		});
	});

	it("needs 1 of a part listed with no BOM line", () => {
		expect(rowHint({ kind: "item", item_code: "BOLT", available: 0, alternatives_in_stock: [z1] })).toEqual({
			alternative: z1,
			available: 0,
		});
	});
});

describe("rowHintText", () => {
	it("says out of stock, or how many there are", () => {
		expect(rowHintText({ alternative: z1, available: 0 })).toBe("Out of stock: use alt");
		expect(rowHintText({ alternative: z1, available: 3 })).toBe("Only 3 available: use alt");
	});
});

describe("pickHint", () => {
	it("offers the alternative that covers the whole quantity", () => {
		expect(pickHint(pick(), new Map())).toEqual({ kind: "swap", alternative: z1, available: 0, backorder: 1 });
	});

	it("names the alternative with the most when none covers the quantity, and offers no swap", () => {
		expect(pickHint(pick({ qty: 20, alternatives: [z1, z9] }), new Map())).toEqual({
			kind: "partial",
			alternative: z1,
			available: 0,
			backorder: 20,
		});
	});

	it("offers no swap and no quantity check when the alternative is stocked in another UOM", () => {
		const box = { item_code: "BOLT-BX", item_name: "BOLT-BX name", stock_uom: "Box", available: 20 };
		expect(pickHint(pick({ qty: 4, alternatives: [box] }), new Map())).toEqual({
			kind: "uom",
			alternative: box,
			available: 0,
			backorder: 4,
		});
	});

	it("offers an alternative in the pick's UOM before one with more stock in another UOM", () => {
		const box = { item_code: "BOLT-BX", item_name: "BOLT-BX name", stock_uom: "Box", available: 20 };
		const nos = { item_code: "BOLT-ZN", item_name: "BOLT-ZN name", stock_uom: "Nos", available: 10 };
		expect(pickHint(pick({ qty: 4, alternatives: [box, nos] }), new Map())).toEqual({
			kind: "swap",
			alternative: nos,
			available: 0,
			backorder: 4,
		});
	});

	it("says what goes on backorder when no alternative has stock", () => {
		expect(pickHint(pick({ qty: 5, available: 2, alternatives: [] }), new Map())).toEqual({
			kind: "short",
			alternative: null,
			available: 2,
			backorder: 3,
		});
	});

	it("leaves out an alternative that is picked already", () => {
		const picks = new Map([["BOLT-SS", { item_code: "BOLT-SS" }]]);
		expect(pickHint(pick({ alternatives: [z1, z9] }), picks).alternative).toEqual(z9);
	});

	it("is nothing when the part has enough, its stock is not known, or the quantity is not a number above 0", () => {
		expect(pickHint(pick({ available: 1 }), new Map())).toBe(null);
		expect(pickHint(pick({ available: null }), new Map())).toBe(null);
		expect(pickHint(pick({ qty: NaN }), new Map())).toBe(null);
	});
});

describe("pickHintText", () => {
	it("words each hint as the approved mockup does", () => {
		expect(pickHintText({ kind: "swap", alternative: z1, available: 0, backorder: 1 }, 1)).toEqual({
			text: "Out of stock: alt BOLT-SS has 12 available.",
			backorder: "",
		});
		expect(pickHintText({ kind: "partial", alternative: z1, available: 0, backorder: 20 }, 20)).toEqual({
			text: "Out of stock: alt BOLT-SS has only 12 of 20.",
			backorder: "Backorder: 20",
		});
		const box = { item_code: "BOLT-BX", stock_uom: "Box", available: 20 };
		expect(pickHintText({ kind: "uom", alternative: box, available: 0, backorder: 4 }, 4)).toEqual({
			text: "Out of stock: alt BOLT-BX has 20 Box available.",
			backorder: "Backorder: 4",
		});
		expect(pickHintText({ kind: "short", alternative: null, available: 0, backorder: 1 }, 1)).toEqual({
			text: "Out of stock. No alternative in stock.",
			backorder: "Backorder: 1",
		});
		expect(pickHintText({ kind: "short", alternative: null, available: 2, backorder: 3 }, 5)).toEqual({
			text: "Only 2 available. No alternative in stock.",
			backorder: "Backorder: 3",
		});
	});
});

describe("hintCounts", () => {
	it("counts the picks an alternative can help and the ones that go on backorder with no help", () => {
		const picks = new Map([
			["A", pick({ item_code: "A" })],
			["B", pick({ item_code: "B", qty: 20 })],
			["C", pick({ item_code: "C", alternatives: [] })],
			["D", pick({ item_code: "D", available: 5 })],
		]);
		expect(hintCounts(picks)).toEqual({ alternative: 2, backorder: 1 });
	});
});
