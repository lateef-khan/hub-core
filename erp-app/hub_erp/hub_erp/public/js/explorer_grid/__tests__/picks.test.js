import { describe, expect, it } from "vitest";
import { applySelection, selectionOf } from "../picks.js";

// A picker of one contractor, keyed by supplier: the rule the Contractor Explorer's dialog uses.
const ONE = { keyOf: (row) => row.supplier, makePick: (row) => ({ ...row }), single: true };
const MANY = { ...ONE, single: false };
const entry = (supplier, key = `row:${supplier}`) => ({ key, row: { supplier }, parent: null });

describe("a picker of one thing", () => {
	it("takes a new pick in place of the one before", () => {
		const picks = new Map();
		const entries = [entry("A"), entry("B")];
		applySelection(picks, entries, {}, { "row:A": true }, ONE);
		expect(applySelection(picks, entries, { "row:A": true }, { "row:B": true }, ONE)).toEqual({
			added: ["B"],
			removed: ["A"],
			rows: [{ supplier: "B" }],
		});
		expect([...picks.keys()]).toEqual(["B"]);
	});

	it("drops the pick before even when its row is no longer loaded", () => {
		const picks = new Map();
		applySelection(picks, [entry("A")], {}, { "row:A": true }, ONE);
		applySelection(picks, [entry("B")], {}, { "row:B": true }, ONE);
		expect([...picks.keys()]).toEqual(["B"]);
	});
});

describe("a picker of many things", () => {
	it("keeps every pick", () => {
		const picks = new Map();
		const entries = [entry("A"), entry("B")];
		applySelection(picks, entries, {}, { "row:A": true, "row:B": true }, MANY);
		expect([...picks.keys()]).toEqual(["A", "B"]);
	});
});

describe("the tick of a row", () => {
	it("is on every row of a picked thing, by its key and not by the row's", () => {
		const picks = new Map([["A", { supplier: "A" }]]);
		expect(selectionOf(picks, [entry("A"), entry("B"), entry("A", "again:A"), { key: "loading" }], ONE.keyOf)).toEqual({
			"row:A": true,
			"again:A": true,
		});
	});
});
