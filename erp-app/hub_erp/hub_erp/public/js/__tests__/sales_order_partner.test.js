import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The order's Partner menu (shipping/partner_send.py): each partner request's reference and status are on its lines.
function open_order(items, { docstatus = 1, can_read_log = false } = {}) {
	const frappe = {
		confirm: vi.fn((_question, yes) => yes()),
		set_route: vi.fn(),
		model: { can_read: vi.fn(() => can_read_log) },
	};
	const server = vi.fn(() => Promise.resolve("PREQ-00002"));
	const { form_handlers } = runDeskScript("sales_order_partner.js", { frappe, server });
	const frm = {
		doc: { name: "SO-1", docstatus, items },
		add_custom_button: vi.fn(),
		reload_doc: vi.fn(() => Promise.resolve()),
	};
	form_handlers["Sales Order"].refresh(frm);
	return { frm, server, frappe };
}

function line(reference, status) {
	return { fulfillment_partner_request: reference, fulfillment_partner_status: status };
}

function buttons(frm) {
	return frm.add_custom_button.mock.calls.map(([label, _click, group]) => [group, label]);
}

describe("the Partner menu of a Sales Order", () => {
	it.each([
		["Queued", ["PREQ-00001: Cancel at partner"]],
		["Sent", ["PREQ-00001: Cancel at partner"]],
		["Send failed", ["PREQ-00001: Send again", "PREQ-00001: Cancel at partner"]],
		["Refused", ["PREQ-00001: Send again", "PREQ-00001: Cancel at partner"]],
		["Cancelling", []],
		["Cancelled", ["PREQ-00001: Send again"]],
		["Cancel failed", ["PREQ-00001: Cancel at partner"]],
		["Cancel refused", ["PREQ-00001: Cancel at partner"]],
	])("offers for a request that is %s: %j", (status, labels) => {
		const { frm } = open_order([line("PREQ-00001", status), line("PREQ-00001", status), line(null, null)]);
		expect(buttons(frm)).toEqual(labels.map((label) => ["Partner", label]));
	});

	it("sends a request again on the server and reloads the order", async () => {
		const { frm, server } = open_order([line("PREQ-00001", "Refused")]);
		await frm.add_custom_button.mock.calls[0][1]();
		expect(server).toHaveBeenCalledWith("hub_erp.shipping.partner_send.send_again", {
			sales_order: "SO-1",
			request_id: "PREQ-00001",
		});
		expect(frm.reload_doc).toHaveBeenCalled();
	});

	it("asks the partner to cancel a request on the server", async () => {
		const { frm, server } = open_order([line("PREQ-00001", "Sent")]);
		await frm.add_custom_button.mock.calls[0][1]();
		expect(server).toHaveBeenCalledWith("hub_erp.shipping.partner_send.cancel_at_partner", {
			sales_order: "SO-1",
			request_id: "PREQ-00001",
		});
	});

	it("opens the order's Integration Requests for a user who may read them", () => {
		const { frm, frappe } = open_order([line("PREQ-00001", "Sent")], { can_read_log: true });
		const [label, click, group] = frm.add_custom_button.mock.calls.at(-1);
		expect([group, label]).toEqual(["Partner", "Partner log"]);
		click();
		expect(frappe.set_route).toHaveBeenCalledWith("List", "Integration Request", {
			reference_doctype: "Sales Order",
			reference_docname: "SO-1",
		});
	});

	it.each([
		["an order with no partner request", [line(null, null)], {}],
		["a draft", [line("PREQ-00001", "Sent")], { docstatus: 0 }],
		["a cancelled order", [line("PREQ-00001", "Cancelled")], { docstatus: 2 }],
	])("is not on %s", (_name, items, options) => {
		expect(open_order(items, { ...options, can_read_log: true }).frm.add_custom_button).not.toHaveBeenCalled();
	});
});
