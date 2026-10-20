import { describe, expect, it } from "vitest";
import { changedFields, countChanges, isComparing, isEdited, isStruck, keepChange } from "../compare.js";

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

describe("countChanges", () => {
	it("counts each kind and not the lines that did not change", () => {
		expect(countChanges([motor, washer, bolt, nut, { ...bolt, key: "b2" }])).toEqual({ added: 1, removed: 1, changed: 2 });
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
