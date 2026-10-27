import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { add_to_table, make_order } from "../add_to_table.js";

// A form with an items table, and Desk's `frappe.model.set_value` writing into it. `calls` is every write, in order.
// `late`, when given, is the UOM a trigger writes from a server call it does not return, as the Material Request's does.
function setup({ rows = [], late } = {}) {
	const calls = [];
	const open = [];
	const frm = {
		doc: { items: rows },
		fields_dict: {
			items: {
				grid: {
					add_new_row: () => {
						const row = { doctype: "Item Row", name: `new${frm.doc.items.length}`, item_code: "" };
						frm.doc.items.push(row);
						return row;
					},
				},
			},
		},
	};
	const messages = [];
	vi.stubGlobal("__", (text, args = []) => text.replace(/\{(\d+)\}/g, (_, index) => args[index]));
	vi.stubGlobal("frappe", {
		model: {
			set_value: (doctype, name, field, value) => {
				calls.push([name, field, value]);
				const row = frm.doc.items.find((candidate) => candidate.name === name);
				row[field] = value;
				if (late && field === "item_code") {
					open.push(
						new Promise((resolve) => setTimeout(resolve, 5)).then(() => {
							calls.push([name, "uom", late]);
							row.uom = late;
						})
					);
				}
				return Promise.resolve();
			},
		},
		after_ajax: () => Promise.all(open.splice(0)),
		run_serially: (tasks) => tasks.reduce((chain, task) => chain.then(task), Promise.resolve()),
		timeout: () => Promise.resolve(),
		show_alert: vi.fn(),
		show_progress: vi.fn(),
		hide_progress: vi.fn(),
		msgprint: (text) => messages.push(text),
	});
	return { frm, calls, messages };
}

beforeEach(() => vi.unstubAllGlobals());
afterEach(() => vi.unstubAllGlobals());

const pick = (item_code, qty, stock_uom = "Nos") => ({ item_code, qty, stock_uom });

describe("add_to_table", () => {
	it("sets the stock UOM before the quantity, so the quantity is not read in the Sales or Purchase UOM", async () => {
		const { frm, calls } = setup();
		await add_to_table(frm, [pick("BOLT", 4)]);
		expect(calls).toEqual([
			["new0", "item_code", "BOLT"],
			["new0", "uom", "Nos"],
			["new0", "qty", 4],
		]);
	});

	it("waits for a trigger's late server call before it sets the UOM and quantity", async () => {
		const { frm } = setup({ late: "Box" });
		await add_to_table(frm, [pick("BOLT", 10)]);
		await new Promise((resolve) => setTimeout(resolve, 10));
		expect(frm.doc.items[0]).toMatchObject({ item_code: "BOLT", uom: "Nos", qty: 10 });
	});

	it("uses the empty first row of a new document before it makes another", async () => {
		const { frm, calls } = setup({ rows: [{ doctype: "Item Row", name: "first", item_code: "" }] });
		await add_to_table(frm, [pick("BOLT", 4), pick("NUT", 2)]);
		expect(calls.filter(([, field]) => field === "item_code")).toEqual([
			["first", "item_code", "BOLT"],
			["new1", "item_code", "NUT"],
		]);
	});

	it("sets the quantity of a part that is on one row already, and leaves a part on two rows alone, and names it", async () => {
		const row = (name, item_code) => ({ doctype: "Item Row", name, item_code });
		const { frm, calls, messages } = setup({ rows: [row("a", "BOLT"), row("b", "NUT"), row("c", "NUT")] });
		const result = await add_to_table(frm, [pick("BOLT", 9, "Box"), pick("NUT", 3)]);
		expect(calls).toEqual([
			["a", "uom", "Box"],
			["a", "qty", 9],
		]);
		expect(result).toEqual({ added: 1, crowded: ["NUT"] });
		expect(messages[0]).toContain("NUT");
	});

	it("fills a table that has no UOM, such as the Warranty Claim's Items, with the item and the quantity", async () => {
		const { frm, calls } = setup();
		await add_to_table(frm, [pick("BOLT", 4)], { uom_field: null });
		expect(calls).toEqual([
			["new0", "item_code", "BOLT"],
			["new0", "qty", 4],
		]);
	});

	it("writes only the quantity for a pick that has no stock UOM", async () => {
		const { frm, calls } = setup();
		await add_to_table(frm, [{ item_code: "BOLT", qty: 2 }]);
		expect(calls.map(([, field]) => field)).toEqual(["item_code", "qty"]);
	});
});

describe("make_order", () => {
	it("asks for a pick first", async () => {
		const { messages } = setup();
		await make_order("Purchase Order", []);
		expect(messages).toEqual(["Tick at least one item first."]);
	});

	it("refuses a quantity that is not more than 0, and names the parts", async () => {
		const { messages } = setup();
		await make_order("Purchase Order", [pick("BOLT", 4), pick("NUT", 0), pick("GEAR", NaN)]);
		expect(messages).toEqual(["Qty must be more than 0: NUT, GEAR"]);
	});
});
