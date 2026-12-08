import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

function refreshed(doc, frappe = {}) {
	const service = { show_case_path: vi.fn() };
	const { form_handlers } = runDeskScript("sales_order.js", {
		globals: { hub_erp: { service }, flt: (value) => Number(value) || 0 },
		frappe,
	});
	const frm = { doc, add_custom_button: vi.fn() };
	form_handlers["Sales Order"].refresh(frm);
	return { frm, service };
}

const ORDER = {
	name: "SAL-ORD-1",
	warranty_claim: "SER-WRN-1",
	docstatus: 1,
	status: "To Deliver",
	items: [{ qty: 1, delivered_qty: 0 }],
};

describe("the Sales Order of a Warranty Claim", () => {
	it("shows the case path bar and Ship items, which opens the Delivery Note the ERP makes from the order", () => {
		const open_mapped_doc = vi.fn();
		const { frm, service } = refreshed(ORDER, { model: { open_mapped_doc } });
		expect(service.show_case_path).toHaveBeenCalledWith(frm);
		const [[label, click, group]] = frm.add_custom_button.mock.calls;
		expect([label, group]).toEqual(["Ship items", undefined]);
		click();
		expect(open_mapped_doc).toHaveBeenCalledWith({
			method: "erpnext.selling.doctype.sales_order.sales_order.make_delivery_note",
			frm,
		});
	});

	it("is left as the ERP has it when the order bills no claim", () => {
		const { frm, service } = refreshed({ ...ORDER, warranty_claim: null });
		expect(service.show_case_path).not.toHaveBeenCalled();
		expect(frm.add_custom_button).not.toHaveBeenCalled();
	});

	it.each([
		["a draft", { docstatus: 0 }],
		["a closed order", { status: "Closed" }],
		["an order on hold", { status: "On Hold" }],
		["an order awaiting payment", { ship_stage: "Awaiting payment" }],
		["an order that ships through its pick sheet (the server refuses a note made by hand)", { __onload: { ships_by_pick_sheet: true } }],
		["an order with every item delivered", { items: [{ qty: 2, delivered_qty: 2 }] }],
		["an order whose items the supplier sends", { items: [{ qty: 1, delivered_qty: 0, delivered_by_supplier: 1 }] }],
	])("has no Ship items for %s", (_, change) => {
		const { frm, service } = refreshed({ ...ORDER, ...change });
		expect(service.show_case_path).toHaveBeenCalled();
		expect(frm.add_custom_button).not.toHaveBeenCalled();
	});

	it("still has Ship items for an order that is part delivered", () => {
		const { frm } = refreshed({ ...ORDER, items: [{ qty: 3, delivered_qty: 1 }] });
		expect(frm.add_custom_button).toHaveBeenCalledOnce();
	});
});

describe("the Sales Order's fulfillment point", () => {
	function changed(doc) {
		const set_value = vi.fn();
		const { form_handlers } = runDeskScript("sales_order.js", {
			globals: { hub_erp: { service: {} }, flt: Number },
			frappe: { model: { set_value } },
		});
		form_handlers["Sales Order"].set_fulfillment_point({ doc });
		return set_value;
	}

	const lines = [
		{ doctype: "Sales Order Item", name: "row-1", fulfillment_point: "Ship queue" },
		{ doctype: "Sales Order Item", name: "row-2", fulfillment_point: null },
	];

	it("moves every line to the new point, as Set Source Warehouse does for warehouses", () => {
		const set_value = changed({ set_fulfillment_point: "Partner ships", items: lines });
		expect(set_value.mock.calls).toEqual([
			["Sales Order Item", "row-1", "fulfillment_point", "Partner ships"],
			["Sales Order Item", "row-2", "fulfillment_point", "Partner ships"],
		]);
	});

	it("leaves the lines as they are when the point is cleared", () => {
		expect(changed({ set_fulfillment_point: "", items: lines })).not.toHaveBeenCalled();
	});
});
