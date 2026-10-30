import { describe, expect, it } from "vitest";
import { calloutOfRow, createLink, focusIndex, lineIndex, rowOfLine } from "../drawing_link.js";

// The drawing shows 7 (a bolt), 8 (a nut and a washer under one callout) and 95 (a screw, drawn twice). Each BOM line
// has its BOM Item row name (l1...), as `get_view` sends it.
const line = (name, item_code, extra = {}) => ({ name, item_code, item_name: `${item_code} name`, qty: 1, uom: "Nos", stock_qty: 1, stock_uom: "Nos", ...extra });
const spot = (callout, ...lines) => ({ callout_number: callout, lines });
const view = {
	name: "GT85",
	bom: "BOM-GT85-001",
	hotspots: [
		spot("7", line("l1", "BOLT", { qty: 2, stock_qty: 2 })),
		spot("8", line("l2", "NUT", { qty: 1, uom: "Box", stock_qty: 24 }), line("l3", "WASHER")),
		spot("95", line("l4", "SCREW")),
		spot("95", line("l4", "SCREW")),
		spot("12"),
	],
};

describe("lineIndex", () => {
	it("maps a BOM Item row to its callout, and a callout to its rows once however many times it is drawn", () => {
		const index = lineIndex(view);
		expect([...index.byLine]).toEqual([
			["l1", "7"],
			["l2", "8"],
			["l3", "8"],
			["l4", "95"],
		]);
		expect([...index.byCallout]).toEqual([
			["7", ["l1"]],
			["8", ["l2", "l3"]],
			["95", ["l4"]],
		]);
	});

	it("reads a number with spaces round it as the number", () => {
		expect([...lineIndex({ hotspots: [spot(" 95 ", line("l9", "SCREW"))] }).byCallout.keys()]).toEqual(["95"]);
	});
});

describe("calloutOfRow", () => {
	const index = lineIndex(view);

	it("is the callout of the BOM line a grid row shows", () => {
		expect(calloutOfRow(index, { kind: "line", item_code: "WASHER", bom_item: "l3" })).toBe("8");
	});

	it("is null for a row that is no line of this BOM: an Item listed alone, an alternative, a line of a sub-BOM", () => {
		expect(calloutOfRow(index, { kind: "item", item_code: "BOLT", bom_item: "" })).toBeNull();
		expect(calloutOfRow(index, { kind: "alternative", item_code: "BOLT-SS" })).toBeNull();
		expect(calloutOfRow(index, { kind: "line", item_code: "BOLT", bom_item: "sub-row-1" })).toBeNull();
	});
});

describe("focusIndex", () => {
	it("is the first row among the grid's rows that is one of the BOM Item rows, skipping loading marks", () => {
		const entries = [{ loading: true }, { row: { bom_item: "l1" } }, { row: { bom_item: "l3" } }, { row: { bom_item: "l2" } }];
		expect(focusIndex(entries, ["l2", "l3"])).toBe(2);
	});

	it("is -1 when none is loaded", () => {
		expect(focusIndex([{ row: { bom_item: "l1" } }], ["l2"])).toBe(-1);
		expect(focusIndex([], ["l2"])).toBe(-1);
	});
});

describe("rowOfLine", () => {
	it("gives the tray the BOM quantity in the stock UOM, and the BOM the line is in", () => {
		expect(rowOfLine(view, view.hotspots[1].lines[0])).toEqual({
			item_code: "NUT",
			item_name: "NUT name",
			stock_qty: 24,
			stock_uom: "Nos",
			line_bom: "BOM-GT85-001",
			kind: "line",
		});
	});
});

describe("the link between the drawing and the grid", () => {
	// A viewer that, like the real one, tells `onSelect` when it selects.
	function setup() {
		const store = { picks: new Map(), focus: null, focusFound: null };
		const notes = [];
		const link = createLink({ view, store, onNote: (text) => notes.push(text) });
		const selected = [];
		const viewer = {
			select(callout) {
				selected.push(callout);
				link.viewerOptions.onSelect(callout);
			},
		};
		link.bind(viewer);
		return { store, notes, link, viewer, selected };
	}

	it("asks the grid to highlight and scroll to the rows of the callout the user clicked", () => {
		const { store, link } = setup();
		link.viewerOptions.onSelect("8");
		expect(store.focus).toEqual({ id: 1, callout: "8", bomItems: ["l2", "l3"], scroll: true });
	});

	it("clears the highlight when the selection is cleared", () => {
		const { store, link } = setup();
		link.viewerOptions.onSelect("8");
		link.viewerOptions.onSelect(null);
		expect(store.focus).toBeNull();
	});

	it("flies the drawing to the callout of the row the user ticked, and highlights it without scrolling the grid", () => {
		const { store, link, selected } = setup();
		expect(link.ticked([{ item_code: "WASHER", bom_item: "l3" }])).toBe("8");
		expect(selected).toEqual(["8"]);
		expect(store.focus).toMatchObject({ callout: "8", bomItems: ["l2", "l3"], scroll: false });
		link.viewerOptions.onSelect("7");
		expect(store.focus.scroll).toBe(true);
	});

	it("flies to the last ticked row that is on the drawing", () => {
		const { link, selected } = setup();
		link.ticked([
			{ item_code: "BOLT", bom_item: "l1" },
			{ item_code: "SCREW", bom_item: "l4" },
			{ item_code: "OIL", bom_item: "other" },
		]);
		expect(selected).toEqual(["95"]);
	});

	it("says so when the ticked row is not on the drawing, and does not move it", () => {
		const { link, selected, notes } = setup();
		expect(link.ticked([{ item_code: "OIL", bom_item: "other" }])).toBeNull();
		expect(selected).toEqual([]);
		expect(notes.at(-1)).toBe("OIL has no callout on this drawing.");
	});

	it("says so when the grid has all its rows and none is the callout's part", () => {
		const { store, link, notes } = setup();
		link.viewerOptions.onSelect("95");
		link.foundChanged(true);
		expect(notes.at(-1)).toBe("");
		link.foundChanged(false);
		expect(notes.at(-1)).toBe("The list does not show the part of callout 95. A filter may hide it.");
		expect(store.focus.callout).toBe("95");
	});

	it("puts a part of the drawing in the Picked tray with the BOM quantity in the stock UOM, once", () => {
		const { store, link } = setup();
		const { lineAction } = link.viewerOptions;
		const nut = view.hotspots[1].lines[0];
		expect(lineAction.isDone(nut)).toBe(false);
		lineAction.run(nut);
		lineAction.run(nut);
		expect([...store.picks.values()]).toEqual([
			{
				item_code: "NUT",
				item_name: "NUT name",
				qty: 24,
				stock_uom: "Nos",
				source: { bom: "BOM-GT85-001", alternative_of: "" },
				available: null,
				alternatives: [],
			},
		]);
		expect(lineAction.isDone(nut)).toBe(true);
	});
});
