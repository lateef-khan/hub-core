import { describe, expect, it } from "vitest";
import { allOfKindLoaded, changeChips, changedFields, isComparing, isEdited, isStruck, keepChange } from "../compare.js";
import { needsNextPage, nextPageParam } from "../../explorer_grid/paging.js";

// The rows of a compare worked out by hand (see test_rows.py): MOTOR added, WASHER removed, BOLT changed (Qty 4 -> 6).
const motor = { key: "m", item_code: "MOTOR", change: "added", previous: {} };
const washer = { key: "w", item_code: "WASHER", change: "removed", previous: {} };
const bolt = { key: "b", item_code: "BOLT", change: "changed", previous: { qty: 4, bom: "BOM-B-001" } };
const nut = { key: "n", item_code: "NUT", change: "", previous: {} };
const entries = [motor, washer, bolt, nut].map((row) => ({ key: row.key, row, depth: 0 }));

describe("isComparing", () => {
	it("needs a BOM and a BOM to compare it with", () => {
		expect(isComparing({ bom: "B2", compare_with: "B1" })).toBe(true);
		expect(isComparing({ compare_with: "B1" })).toBe(false);
		expect(isComparing({ bom: "B2", compare_with: "" })).toBe(false);
		expect(isComparing(undefined)).toBe(false);
	});
});

describe("changeChips", () => {
	it("takes the counts of all pages from the server, in the order added, removed, changed", () => {
		const chips = changeChips({ added: 150, removed: 2, changed: 0, unchanged: 40 });
		expect(chips.map((chip) => [chip.kind, chip.sign, chip.count])).toEqual([
			["added", "+", 150],
			["removed", "−", 2],
			["changed", "~", 0],
		]);
	});

	it("counts nothing before the first page arrives", () => {
		expect(changeChips(undefined).map((chip) => chip.count)).toEqual([0, 0, 0]);
	});
});

describe("a compare larger than one page", () => {
	// Page 1 of a compare with page size 2: the server sends the added lines first, the removed ones on later pages.
	const firstPage = { rows: [motor, { ...motor, key: "m2" }], total: 3, next_start: 2, changes: { added: 2, removed: 1, changed: 0 } };
	const loaded = firstPage.rows.map((row) => ({ key: row.key, row, depth: 0 }));

	it("counts the chips from the server, not from the rows loaded so far", () => {
		expect(changeChips(firstPage.changes).find((chip) => chip.kind === "removed").count).toBe(1);
	});

	it("asks for the next page when the removed chip is picked before the removed lines are loaded", () => {
		const kept = keepChange(loaded, "removed");
		expect(kept).toEqual([]);
		// The virtualizer then draws only the "Loading more..." row, at index 0.
		expect(needsNextPage({ lastDrawn: 0, rowCount: kept.length, hasNextPage: nextPageParam(firstPage) !== undefined, busy: false })).toBe(true);
	});

	it("stops on the last page", () => {
		expect(nextPageParam({ ...firstPage, next_start: null })).toBeUndefined();
	});
});

describe("keepChange", () => {
	it("keeps only the kind a chip picked", () => {
		expect(keepChange(entries, "removed").map((entry) => entry.row.item_code)).toEqual(["WASHER"]);
		expect(keepChange(entries, "changed").map((entry) => entry.row.item_code)).toEqual(["BOLT"]);
	});

	it("keeps all of them when no chip is picked", () => {
		expect(keepChange(entries, "")).toHaveLength(4);
	});
});

describe("isEdited and isStruck", () => {
	it("marks only the cells of a changed line that changed", () => {
		expect(isEdited(bolt, "qty")).toBe(true);
		expect(isEdited(bolt, "uom")).toBe(false);
		expect(isEdited(motor, "qty")).toBe(false);
	});

	it("strikes through a removed line but not its stock", () => {
		expect(isStruck(washer, "item_name")).toBe(true);
		expect(isStruck(washer, "stock")).toBe(false);
		expect(isStruck(washer, "available")).toBe(false);
		expect(isStruck(washer, "change")).toBe(false);
		expect(isStruck(motor, "item_name")).toBe(false);
	});
});

describe("changedFields", () => {
	it("names the sub-BOM by its BOM Item field", () => {
		expect(changedFields(bolt)).toEqual(["qty", "bom_no"]);
		expect(changedFields(motor)).toEqual([]);
	});
});

describe("allOfKindLoaded", () => {
	const changes = { added: 1, removed: 1, changed: 1, unchanged: 1 };

	it("is true once the loaded rows hold every row of the picked kind, so later pages are not asked for", () => {
		expect(allOfKindLoaded([motor], "added", changes)).toBe(true);
		expect(needsNextPage({ lastDrawn: 0, rowCount: 1, hasNextPage: !allOfKindLoaded([motor], "added", changes), busy: false })).toBe(false);
	});

	it("is false while rows of the picked kind are still on later pages", () => {
		expect(allOfKindLoaded([motor], "removed", changes)).toBe(false);
	});

	it("is false with no chip picked, or before the counts arrive", () => {
		expect(allOfKindLoaded([motor, washer, bolt, nut], "", changes)).toBe(false);
		expect(allOfKindLoaded([motor], "added", undefined)).toBe(false);
	});
});
