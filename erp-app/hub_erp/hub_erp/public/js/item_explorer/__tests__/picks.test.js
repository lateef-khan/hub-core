import { describe, expect, it } from "vitest";
import { addPick, applySelection, firstQty, invalidPicks, makePick, selectionOf, setQty, swapPick, undoSwap } from "../picks.js";

const line = (item_code, stock_qty, extra = {}) => ({
	key: `bom:B1/line:${item_code}`,
	kind: "line",
	item_code,
	item_name: `${item_code} name`,
	stock_qty,
	stock_uom: "Nos",
	line_bom: "BOM-M-001",
	...extra,
});
const entry = (row, parent = null) => ({ key: row.key, row, parent });

describe("firstQty", () => {
	it("is the BOM quantity in the stock UOM", () => {
		expect(firstQty(line("BOLT", 4))).toBe(4);
	});

	it("is the quantity of the line an alternative replaces", () => {
		const alternative = { kind: "alternative", item_code: "BOLT-SS", stock_qty: null };
		expect(firstQty(alternative, line("BOLT", 6))).toBe(6);
	});

	it("is 1 for a part with no BOM line, or a line of 0", () => {
		expect(firstQty({ item_code: "BOLT" })).toBe(1);
		expect(firstQty(line("BOLT", 0))).toBe(1);
	});
});

describe("makePick", () => {
	it("keeps what the tray shows, the BOM the part came from, and the stock its hint reads", () => {
		const alternative = { item_code: "BOLT-SS", item_name: "BOLT-SS name", stock_uom: "Nos", available: 12 };
		expect(makePick(line("BOLT", 4, { available: 0, alternatives_in_stock: [alternative] }))).toEqual({
			item_code: "BOLT",
			item_name: "BOLT name",
			qty: 4,
			stock_uom: "Nos",
			source: { bom: "BOM-M-001", alternative_of: "" },
			available: 0,
			alternatives: [alternative],
		});
	});

	it("knows no stock for a part picked from a drawing, which sends none", () => {
		const pick = makePick({ kind: "line", item_code: "BOLT", stock_qty: 2, stock_uom: "Nos", line_bom: "BOM-M-001" });
		expect([pick.available, pick.alternatives]).toEqual([null, []]);
	});

	it("names the part an alternative stands for", () => {
		const alternative = { key: "alt:x/BOLT-SS", kind: "alternative", item_code: "BOLT-SS", stock_uom: "Nos" };
		expect(makePick(alternative, line("BOLT", 6)).source).toEqual({ bom: "", alternative_of: "BOLT" });
	});
});

describe("picks", () => {
	it("picks a part once, whichever row it was ticked on", () => {
		const picks = new Map();
		expect(addPick(picks, entry(line("BOLT", 4)))).toBe(true);
		expect(addPick(picks, entry(line("BOLT", 9, { key: "bom:B2/line:BOLT" })))).toBe(false);
		expect([...picks.values()].map((pick) => [pick.item_code, pick.qty])).toEqual([["BOLT", 4]]);
	});

	it("takes a part out, and sets a quantity only for a part that is picked", () => {
		const picks = new Map();
		addPick(picks, entry(line("BOLT", 4)));
		setQty(picks, "BOLT", 7);
		setQty(picks, "NUT", 7);
		expect(picks.get("BOLT").qty).toBe(7);
		expect(picks.has("NUT")).toBe(false);
	});

	it("names the picks whose quantity is not more than 0, an empty box included", () => {
		const picks = new Map();
		addPick(picks, entry(line("BOLT", 4)));
		addPick(picks, entry(line("NUT", 2)));
		addPick(picks, entry(line("GEAR", 2)));
		setQty(picks, "NUT", 0);
		setQty(picks, "GEAR", NaN);
		expect(invalidPicks([...picks.values()]).map((pick) => pick.item_code)).toEqual(["NUT", "GEAR"]);
	});
});

describe("the tick of a row", () => {
	const bolt = line("BOLT", 4);
	const nut = line("NUT", 2);

	it("is on every row of a picked part", () => {
		const picks = new Map();
		addPick(picks, entry(bolt));
		const again = line("BOLT", 4, { key: "bom:B2/line:BOLT" });
		expect(selectionOf(picks, [entry(bolt), entry(nut), entry(again)])).toEqual({
			[bolt.key]: true,
			[again.key]: true,
		});
	});

	it("stays on the same part when a sort or a refresh brings other rows and other keys", () => {
		const picks = new Map();
		applySelection(picks, [entry(bolt), entry(nut)], {}, { [nut.key]: true });
		const afterSort = [entry(nut), entry({ ...bolt, key: "item:BOLT", kind: "item" })];
		expect(selectionOf(picks, afterSort)).toEqual({ [nut.key]: true });
		expect(selectionOf(picks, [])).toEqual({});
		expect(picks.has("NUT")).toBe(true);
	});

	it("adds a part when its row is ticked, and takes it out when the row is cleared", () => {
		const picks = new Map();
		const entries = [entry(bolt), entry(nut)];
		expect(applySelection(picks, entries, {}, { [bolt.key]: true })).toEqual({ added: ["BOLT"], removed: [], rows: [bolt] });
		expect(applySelection(picks, entries, { [bolt.key]: true }, {})).toEqual({ added: [], removed: ["BOLT"], rows: [] });
		expect(picks.size).toBe(0);
	});

	it("leaves a pick alone when its row is not among the rows asked about", () => {
		const picks = new Map();
		addPick(picks, entry(bolt));
		applySelection(picks, [entry(nut)], {}, { [nut.key]: true });
		expect([...picks.keys()]).toEqual(["BOLT", "NUT"]);
	});

	it("gives an alternative the quantity of the row it opened under", () => {
		const picks = new Map();
		const alternative = { key: "alt:x/BOLT-SS", kind: "alternative", item_code: "BOLT-SS", stock_uom: "Nos" };
		applySelection(picks, [entry(alternative, bolt)], {}, { [alternative.key]: true });
		expect(picks.get("BOLT-SS").qty).toBe(4);
	});
});

describe("swapPick", () => {
	const alternative = { item_code: "BOLT-ZN", item_name: "BOLT-ZN name", stock_uom: "Box", available: 20 };
	const picked = () => {
		const picks = new Map();
		addPick(picks, entry(line("NUT", 2)));
		addPick(picks, entry(line("BOLT", 4, { available: 0, alternatives_in_stock: [alternative] })));
		addPick(picks, entry(line("GEAR", 1)));
		setQty(picks, "BOLT", 6);
		return picks;
	};

	it("puts the alternative in the part's place with the part's quantity, and says what it stands for", () => {
		const picks = picked();
		swapPick(picks, "BOLT", alternative);
		expect([...picks.keys()]).toEqual(["NUT", "BOLT-ZN", "GEAR"]);
		expect(picks.get("BOLT-ZN")).toEqual({
			item_code: "BOLT-ZN",
			item_name: "BOLT-ZN name",
			qty: 6,
			stock_uom: "Box",
			source: { bom: "BOM-M-001", alternative_of: "BOLT" },
			available: 20,
			alternatives: [],
		});
	});

	it("is undone: the part comes back in its place, as it was", () => {
		const picks = picked();
		const before = [...picks.entries()].map(([key, pick]) => [key, { ...pick }]);
		const swap = swapPick(picks, "BOLT", alternative);
		undoSwap(picks, swap);
		expect([...picks.entries()]).toEqual(before);
	});
});
