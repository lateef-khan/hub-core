import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The Sales Order list with ERPNext's own onload already registered, and a list with SO-1 and SO-2 ticked.
function loadList(answers, filters = [], globals = {}) {
	const erpnext_onload = vi.fn();
	const actions = {};
	const call = vi.fn(({ method }) => Promise.resolve({ message: answers[method] }));
	const msgprint = vi.fn();
	const loaded = runDeskScript("sales_order_list.js", {
		globals: { URLSearchParams, ...globals },
		frappe: {
			listview_settings: { "Sales Order": { onload: erpnext_onload } },
			model: { can_create: () => true, can_write: () => true, can_submit: () => true },
			call,
			msgprint,
		},
	});
	const listview = {
		page: { add_action_item: (label, action) => (actions[label] = action) },
		get_checked_items: () => ["SO-1", "SO-2"],
		filter_area: { get: () => filters },
		refresh: vi.fn(),
	};
	loaded.frappe.listview_settings["Sales Order"].onload(listview);
	return { ...loaded, actions, call, msgprint, erpnext_onload, listview };
}

const settle = () => new Promise((resolve) => setTimeout(resolve));

describe("the ship queue's bulk actions in the Sales Order list", () => {
	it("keeps ERPNext's own list actions", () => {
		const { erpnext_onload, listview } = loadList({});
		expect(erpnext_onload).toHaveBeenCalledWith(listview);
	});

	it("prints the pick sheets it made as one PDF in the Delivery Note\u2019s default print format", async () => {
		const { actions, call, msgprint, sandbox } = loadList({
			"hub_erp.shipping.actions.make_pick_sheets": {
				delivery_notes: ["DN-1"],
				skipped: [{ order: "SO-2", stage: "Back ordered", reason: "" }],
				failed: [],
			},
		});
		actions["Print pick sheets"]();
		await settle();
		expect(call.mock.calls[0][0].args).toEqual({ orders: ["SO-1", "SO-2"], point: null });
		const dialog = msgprint.mock.calls[0][0];
		expect(dialog.message).toBe("{0} pick sheets made.<br>SO-2: not in Ready (Back ordered)");
		dialog.primary_action.action();
		const url = new URL(sandbox.window.open.mock.calls[0][0], "https://erp.example");
		expect(url.pathname).toBe("/api/method/frappe.utils.print_format.download_multi_pdf");
		expect(url.searchParams.get("doctype")).toBe("Delivery Note");
		expect(JSON.parse(url.searchParams.get("name"))).toEqual(["DN-1"]);
		expect(url.searchParams.has("format")).toBe(false);
	});

	it("says which back orders it could not fill", async () => {
		const { actions, msgprint } = loadList({
			"hub_erp.shipping.actions.reserve_stock": {
				reserved: [{ order: "SO-1", stage: "Ready" }],
				skipped: [{ order: "SO-2", stage: "Back ordered", reason: "not enough free stock" }],
				failed: [],
			},
		});
		actions["Reserve stock"]();
		await settle();
		expect(msgprint.mock.calls[0][0].message).toBe(
			"Stock reserved for {0} orders; {1} of them are Ready.<br>SO-2: not enough free stock"
		);
	});

	it("hands over the pick sheets of the orders in Ready for pickup and says which it left", async () => {
		const { actions, call, msgprint } = loadList(
			{
				"hub_erp.shipping.actions.hand_over": {
					handed_over: [{ order: "SO-1", stage: "Collected", delivery_notes: ["DN-1"] }],
					skipped: [{ order: "SO-2", stage: "Picking", reason: "" }],
					failed: [],
				},
			},
			[["Sales Order Item", "fulfillment_point", "=", "Counter", false]]
		);
		actions["Hand over"]();
		await settle();
		expect(call.mock.calls[0][0].args).toEqual({ orders: ["SO-1", "SO-2"], point: "Counter" });
		expect(msgprint.mock.calls[0][0].message).toBe("{0} orders handed over.<br>SO-2: not in Ready for pickup (Picking)");
	});

	it("counts an order with two works handed over once", async () => {
		const { actions, msgprint } = loadList(
			{
				"hub_erp.shipping.actions.hand_over": {
					handed_over: [
						{ order: "SO-1", stage: "Collected", delivery_notes: ["DN-1"] },
						{ order: "SO-1", stage: "Collected", delivery_notes: ["DN-2"] },
					],
					skipped: [],
					failed: [],
				},
			},
			[],
			{ __: (text, args = []) => text.replace(/\{(\d+)\}/g, (_, idx) => args[idx]) }
		);
		actions["Hand over"]();
		await settle();
		expect(msgprint.mock.calls[0][0].message).toBe("1 orders handed over.");
	});

	it("in a fulfillment point's tab, works on that point's lines only", async () => {
		const answer = { delivery_notes: [], reserved: [], skipped: [], failed: [] };
		const { actions, call } = loadList(
			{
				"hub_erp.shipping.actions.make_pick_sheets": answer,
				"hub_erp.shipping.actions.reserve_stock": answer,
			},
			[
				["Sales Order Item", "fulfillment_point", "=", "Partner ships", false],
				["Sales Order Item", "ship_stage", "=", "Back ordered", false],
			]
		);
		actions["Print pick sheets"]();
		actions["Reserve stock"]();
		await settle();
		expect(call.mock.calls.map((args) => args[0].args.point)).toEqual(["Partner ships", "Partner ships"]);
	});

	it("shows the stage as a coloured pill", () => {
		const { frappe } = loadList({});
		const format = frappe.listview_settings["Sales Order"].formatters.ship_stage;
		expect(format("Ready")).toBe('<span class="indicator-pill blue">Ready</span>');
		expect(format("")).toBe("");
	});
});
