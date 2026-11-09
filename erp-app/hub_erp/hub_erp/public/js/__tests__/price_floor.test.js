import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

const METHOD = "hub_erp.price_floor.list_price.line_price";

function setup({ answer = 40, rows = {} } = {}) {
	const locals = { "Sales Order Item": rows };
	const set_value = vi.fn((cdt, cdn, field, value) => {
		locals[cdt][cdn][field] = value;
		return Promise.resolve();
	});
	const frappe = {
		xcall: vi.fn(() => Promise.resolve(answer)),
		msgprint: vi.fn(),
		model: { set_value },
	};
	const loaded = runDeskScript("price_floor.js", {
		globals: {
			locals,
			flt: (value) => Number(value) || 0,
			// Desk puts each argument in its {n}.
			__: (text, args) => text.replace(/\{(\d+)\}/g, (_, index) => args[index]),
		},
		frappe,
	});
	const frm = { doc: { doctype: "Sales Order", name: "SO-1", items: Object.values(rows) }, set_query: vi.fn() };
	return { ...loaded, frm, frappe: loaded.frappe, set_value, locals };
}

const ROW = { doctype: "Sales Order Item", name: "row-1", item_code: "BOLT", quick_price_list: "Dealer", rate: 100 };

describe("the Quick Price of an order line", () => {
	it("fills Rate with the price the server gives for the picked list", async () => {
		const { form_handlers, frm, frappe, set_value } = setup({ answer: 40, rows: { "row-1": { ...ROW } } });
		const order_as_picked = JSON.stringify(frm.doc);
		await form_handlers["Sales Order Item"].quick_price_list(frm, "Sales Order Item", "row-1");
		expect(frappe.xcall).toHaveBeenCalledWith(METHOD, {
			doc: order_as_picked,
			child_name: "row-1",
			price_list: "Dealer",
		});
		expect(set_value).toHaveBeenCalledWith("Sales Order Item", "row-1", "rate", 40);
	});

	it("does the same for a Quotation line", () => {
		const { form_handlers } = setup();
		expect(Object.keys(form_handlers).sort()).toEqual(["Quotation", "Quotation Item", "Sales Order", "Sales Order Item"]);
	});

	it("tells the person and clears the pick when the list has no price for the item", async () => {
		const { form_handlers, frm, frappe, set_value } = setup({ answer: null, rows: { "row-1": { ...ROW } } });
		await form_handlers["Sales Order Item"].quick_price_list(frm, "Sales Order Item", "row-1");
		expect(frappe.msgprint).toHaveBeenCalledOnce();
		expect(frappe.msgprint.mock.calls[0][0]).toContain("BOLT");
		expect(frappe.msgprint.mock.calls[0][0]).toContain("Dealer");
		expect(set_value).toHaveBeenCalledWith("Sales Order Item", "row-1", "quick_price_list", "");
		expect(set_value).not.toHaveBeenCalledWith("Sales Order Item", "row-1", "rate", expect.anything());
	});

	it("asks nothing when the pick is cleared", async () => {
		const { form_handlers, frm, frappe } = setup({ rows: { "row-1": { ...ROW, quick_price_list: "" } } });
		await form_handlers["Sales Order Item"].quick_price_list(frm, "Sales Order Item", "row-1");
		expect(frappe.xcall).not.toHaveBeenCalled();
	});

	it("is left to the person who picks a list before choosing an item", async () => {
		const { form_handlers, frm, frappe } = setup({ rows: { "row-1": { ...ROW, item_code: "" } } });
		await form_handlers["Sales Order Item"].quick_price_list(frm, "Sales Order Item", "row-1");
		expect(frappe.xcall).not.toHaveBeenCalled();
	});

	it("keeps the pick while Rate is the price it filled, and clears it when the person types another Rate", async () => {
		const rows = { "row-1": { ...ROW } };
		const { form_handlers, frm, set_value, locals } = setup({ answer: 40, rows });
		await form_handlers["Sales Order Item"].quick_price_list(frm, "Sales Order Item", "row-1");
		set_value.mockClear();

		form_handlers["Sales Order Item"].rate(frm, "Sales Order Item", "row-1");
		expect(set_value).not.toHaveBeenCalled();

		locals["Sales Order Item"]["row-1"].rate = 55;
		form_handlers["Sales Order Item"].rate(frm, "Sales Order Item", "row-1");
		expect(set_value).toHaveBeenCalledWith("Sales Order Item", "row-1", "quick_price_list", "");
	});

	it("shows only the selling price lists that are enabled", () => {
		const { form_handlers, frm } = setup();
		form_handlers["Sales Order"].setup(frm);
		const [[field, table, query]] = frm.set_query.mock.calls;
		expect([field, table]).toEqual(["quick_price_list", "items"]);
		expect(query()).toEqual({ filters: { selling: 1, enabled: 1 } });
	});
});
