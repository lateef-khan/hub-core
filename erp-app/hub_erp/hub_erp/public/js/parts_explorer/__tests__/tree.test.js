import { describe, expect, it } from "vitest";
import { LOADING, canOpen, flatten, nodeOf } from "../tree.js";

const row = (key, indent = 0, extra = {}) => ({ key, indent, item_code: key, ...extra });

describe("flatten", () => {
	const machine = row("item:MACHINE", 0, { has_children: true });
	const other = row("item:OTHER");
	const partA = row("bom:B1/line:1", 1, { has_children: true });
	const partC = row("bom:B1/line:2", 1);
	const partB = row("bom:B2/line:1", 2);

	it("lists the top rows in order when nothing is open", () => {
		const entries = flatten([machine, other], { "item:MACHINE": [partA, partC] }, {});
		expect(entries.map((entry) => entry.key)).toEqual(["item:MACHINE", "item:OTHER"]);
	});

	it("puts the rows of an open row right under it, down through a second level", () => {
		const children = { "item:MACHINE": [partA, partC], "bom:B1/line:1": [partB] };
		const open = { "item:MACHINE": true, "bom:B1/line:1": true };
		const entries = flatten([machine, other], children, open);
		expect(entries.map((entry) => [entry.key, entry.depth])).toEqual([
			["item:MACHINE", 0],
			["bom:B1/line:1", 1],
			["bom:B2/line:1", 2],
			["bom:B1/line:2", 1],
			["item:OTHER", 0],
		]);
	});

	it("keeps the rows of a closed row out, and keeps them when it opens again", () => {
		const children = { "item:MACHINE": [partA] };
		expect(flatten([machine], children, { "item:MACHINE": false })).toHaveLength(1);
		expect(flatten([machine], children, { "item:MACHINE": true })).toHaveLength(2);
	});

	it("draws one Loading line under an open row whose rows are on the way", () => {
		const entries = flatten([machine, other], { "item:MACHINE": LOADING }, { "item:MACHINE": true });
		expect(entries.map((entry) => entry.key)).toEqual(["item:MACHINE", "loading:item:MACHINE", "item:OTHER"]);
		expect(entries[1]).toMatchObject({ row: null, loading: true, depth: 1 });
	});

	it("draws nothing under an open row that has no answer yet and is not loading", () => {
		expect(flatten([machine], {}, { "item:MACHINE": true })).toHaveLength(1);
	});

	it("takes the depth from the row's indent, so a page that holds nested rows keeps its shape", () => {
		const entries = flatten([row("bom:B1/line:1"), row("bom:B1/line:1/line:2", 1), row("bom:B1/line:1/line:3", 2)], {}, {});
		expect(entries.map((entry) => entry.depth)).toEqual([0, 1, 2]);
	});
});

describe("canOpen", () => {
	it("opens a row with children", () => {
		expect(canOpen({ has_children: true }, false)).toBe(true);
		expect(canOpen({ has_children: false }, false)).toBe(false);
	});

	it("opens nothing when the page already holds the rows under each top row", () => {
		expect(canOpen({ has_children: true }, true)).toBe(false);
	});
});

describe("nodeOf", () => {
	it("sends only what get_children reads", () => {
		const found = nodeOf({ key: "bom:B/line:1", kind: "line", item_code: "A", indent: 1, bom: "BOM-A-001", stock_qty: 2, stock: 5, item_name: "x" });
		expect(found).toEqual({ key: "bom:B/line:1", kind: "line", item_code: "A", indent: 1, bom: "BOM-A-001", stock_qty: 2 });
	});
});
