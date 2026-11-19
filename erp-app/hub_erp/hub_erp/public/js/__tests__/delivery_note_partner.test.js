import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The Partner menu of a partner send (shipping/partner_send.py): a draft Delivery Note on a Partner point.
function open_note(doc, { can_read_log = false, answer = "MAT-DN-00001" } = {}) {
	const frappe = {
		confirm: vi.fn((_question, yes) => yes()),
		set_route: vi.fn(),
		model: { can_read: vi.fn(() => can_read_log) },
	};
	const server = vi.fn(() => Promise.resolve(answer));
	const { form_handlers } = runDeskScript("delivery_note_partner.js", { frappe, server });
	const frm = {
		doc: { name: "MAT-DN-00001", docstatus: 0, fulfillment_point: "Partner ships", ...doc },
		add_custom_button: vi.fn(),
		reload_doc: vi.fn(() => Promise.resolve()),
	};
	form_handlers["Delivery Note"].refresh(frm);
	return { frm, server, frappe };
}

function buttons(frm) {
	return frm.add_custom_button.mock.calls.map(([label, _click, group]) => [group, label]);
}

describe("the Partner menu of a partner send", () => {
	it.each([
		["Queued", ["Cancel at partner"]],
		["Sent", ["Cancel at partner"]],
		["Send failed", ["Send again", "Cancel at partner"]],
		["Refused", ["Send again", "Cancel at partner"]],
		["Cancelling", []],
		["Cancel failed", ["Cancel at partner"]],
		["Cancel refused", ["Cancel at partner"]],
	])("offers for a draft that is %s: %j", (partner_status, labels) => {
		const { frm } = open_note({ partner_status });
		expect(buttons(frm)).toEqual(labels.map((label) => ["Partner", label]));
	});

	it("offers Send again on a discarded (cancelled) send", () => {
		const { frm } = open_note({ docstatus: 2, partner_status: "" });
		expect(buttons(frm)).toEqual([["Partner", "Send again"]]);
	});

	it("sends a failed send again on the server and reloads the note", async () => {
		const { frm, server } = open_note({ partner_status: "Refused" });
		await frm.add_custom_button.mock.calls[0][1]();
		expect(server).toHaveBeenCalledWith("hub_erp.shipping.partner_send.send_again", { delivery_note: "MAT-DN-00001" });
		expect(frm.reload_doc).toHaveBeenCalled();
	});

	it("opens the new note that Send again makes for a discarded send", async () => {
		const { frm, frappe } = open_note({ docstatus: 2 }, { answer: "MAT-DN-00002" });
		await frm.add_custom_button.mock.calls[0][1]();
		expect(frappe.set_route).toHaveBeenCalledWith("Form", "Delivery Note", "MAT-DN-00002");
	});

	it("asks the partner to cancel on the server", async () => {
		const { frm, server } = open_note({ partner_status: "Sent" }, { answer: "Cancelling" });
		await frm.add_custom_button.mock.calls[0][1]();
		expect(server).toHaveBeenCalledWith("hub_erp.shipping.partner_send.cancel_at_partner", { delivery_note: "MAT-DN-00001" });
		expect(frm.reload_doc).toHaveBeenCalled();
	});

	it("opens every call of the send's reference for a user who may read them", () => {
		// The rest of a part ship keeps the first note's reference.
		const { frm, frappe } = open_note({ name: "MAT-DN-00003", partner_status: "Sent", partner_backorder_of: "MAT-DN-00001" }, { can_read_log: true });
		const [label, click, group] = frm.add_custom_button.mock.calls.at(-1);
		expect([group, label]).toEqual(["Partner", "Partner log"]);
		click();
		expect(frappe.set_route).toHaveBeenCalledWith("List", "Integration Request", {
			reference_doctype: "Delivery Note",
			request_id: "MAT-DN-00001",
		});
	});

	it.each([
		["a note that is not a partner send", { fulfillment_point: "" }],
		["a shipped (submitted) send", { docstatus: 1, partner_status: "Sent" }],
	])("is not on %s", (_name, doc) => {
		expect(open_note(doc, { can_read_log: true }).frm.add_custom_button).not.toHaveBeenCalled();
	});
});
