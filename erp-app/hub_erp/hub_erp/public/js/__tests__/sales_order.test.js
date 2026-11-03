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
	it("shows the case path bar and Ship items, which opens the Delivery Note ERPNext makes from the order", () => {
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

	it("is left as ERPNext has it when the order bills no claim", () => {
		const { frm, service } = refreshed({ ...ORDER, warranty_claim: null });
		expect(service.show_case_path).not.toHaveBeenCalled();
		expect(frm.add_custom_button).not.toHaveBeenCalled();
	});

	it.each([
		["a draft", { docstatus: 0 }],
		["a closed order", { status: "Closed" }],
		["an order on hold", { status: "On Hold" }],
		["an order awaiting payment", { ship_stage: "Awaiting payment" }],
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
