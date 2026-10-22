import { describe, expect, it } from "vitest";
import { planRows, spotsFromRows, viewRows } from "../rows.js";

const row = (name, callout, extra = {}) => ({ name, callout_number: callout, x: 1, y: 2, w: 6, h: 4, anchors: null, checked: 0, source: "PDF text", ...extra });
const keys = (rows) => new Map(rows.map((one) => [one.name, one.name]));

describe("spotsFromRows", () => {
	it("keys a spot by its row's name and reads the anchors as data", () => {
		const [spot] = spotsFromRows([row("r1", "7", { anchors: "[[10, 20], [30, 40]]", checked: 1 })]);
		expect(spot).toEqual({ key: "r1", callout_number: "7", x: 1, y: 2, w: 6, h: 4, anchors: [[10, 20], [30, 40]], checked: 1, source: "PDF text" });
	});

	it("takes anchors that are already data, and none, and text that is not JSON as no anchors", () => {
		const spots = spotsFromRows([row("a", "1", { anchors: [[1, 2]] }), row("b", "2"), row("c", "3", { anchors: "{oops" })]);
		expect(spots.map((spot) => spot.anchors)).toEqual([[[1, 2]], null, null]);
	});

	it("reads an empty number and an empty source as empty text, and any Check value as 0 or 1", () => {
		const [spot] = spotsFromRows([row("a", null, { source: null, checked: true })]);
		expect(spot).toMatchObject({ callout_number: "", source: "", checked: 1 });
	});
});

describe("viewRows", () => {
	it("gives each spot the BOM lines of its number", () => {
		const spots = spotsFromRows([row("a", "7"), row("b", "9")]);
		const callouts = { "7": [{ item_code: "BOLT" }] };
		expect(viewRows(spots, callouts).map((one) => one.lines)).toEqual([[{ item_code: "BOLT" }], []]);
	});
});

describe("planRows", () => {
	const rows = [row("a", "1"), row("b", "2"), row("c", "3")];

	it("plans nothing when the spots are the rows", () => {
		const plan = planRows(rows, keys(rows), spotsFromRows(rows));
		expect(plan).toEqual({ remove: [], update: [], add: [], order: ["a", "b", "c"] });
	});

	it("plans an update with only the fields that differ", () => {
		const spots = spotsFromRows(rows);
		spots[1] = { ...spots[1], x: 50, checked: 1 };
		const plan = planRows(rows, keys(rows), spots);
		expect(plan.update).toEqual([{ key: "b", name: "b", fields: { x: 50, checked: 1 } }]);
		expect(plan.add).toEqual([]);
		expect(plan.remove).toEqual([]);
	});

	it("plans the removal of a row whose spot is gone", () => {
		const spots = spotsFromRows(rows).filter((spot) => spot.key !== "b");
		const plan = planRows(rows, keys(rows), spots);
		expect(plan.remove).toEqual(["b"]);
		expect(plan.order).toEqual(["a", "c"]);
	});

	it("plans a new row for a spot with no row, with its anchors as JSON text", () => {
		const spots = [...spotsFromRows(rows), { key: "new1", callout_number: "9", x: 5, y: 6, w: 8, h: 6, anchors: [[1, 2]], checked: 1, source: "Editor" }];
		const plan = planRows(rows, keys(rows), spots);
		expect(plan.add).toEqual([{ key: "new1", fields: { callout_number: "9", x: 5, y: 6, w: 8, h: 6, checked: 1, source: "Editor", anchors: "[[1,2]]" } }]);
		expect(plan.order).toEqual(["a", "b", "c", "new1"]);
	});

	it("plans a new row again for a spot whose row was removed (undo of a delete)", () => {
		const left = rows.filter((one) => one.name !== "b");
		const plan = planRows(left, keys(left), spotsFromRows(rows));
		expect(plan.add.map((one) => one.key)).toEqual(["b"]);
		expect(plan.add[0].fields).toMatchObject({ callout_number: "2", x: 1, y: 2, w: 6, h: 4 });
		expect(plan.order).toEqual(["a", "b", "c"]);
	});
});
