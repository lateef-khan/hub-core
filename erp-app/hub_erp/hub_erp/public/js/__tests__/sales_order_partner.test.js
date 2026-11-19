import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The order's Partner menu (shipping/partner_send.py): it opens the order's partner sends, which the server counts on load.
function open_order({ docstatus = 1, partner_notes = 2 } = {}) {
	const frappe = { set_route: vi.fn() };
	const { form_handlers } = runDeskScript("sales_order_partner.js", { frappe });
	const frm = {
		doc: { name: "SO-1", docstatus, __onload: { hub_erp_partner_notes: partner_notes } },
		add_custom_button: vi.fn(),
	};
	form_handlers["Sales Order"].refresh(frm);
	return { frm, frappe };
}

describe("the Partner menu of a Sales Order", () => {
	it("opens the order's partner sends: its Delivery Notes on a Partner point", () => {
		const { frm, frappe } = open_order();
		const [label, click, group] = frm.add_custom_button.mock.calls[0];
		expect([group, label]).toEqual(["Partner", "Partner sends"]);
		click();
		expect(frappe.set_route).toHaveBeenCalledWith("List", "Delivery Note", {
			against_sales_order: "SO-1",
			fulfillment_point: ["is", "set"],
		});
	});

	it.each([
		["an order with no partner send", { partner_notes: 0 }],
		["a draft", { docstatus: 0 }],
	])("is not on %s", (_name, options) => {
		expect(open_order(options).frm.add_custom_button).not.toHaveBeenCalled();
	});
});
