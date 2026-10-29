import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

function load() {
	const dialogs = [];
	class Dialog {
		constructor(options) {
			Object.assign(this, options);
			this.show = vi.fn();
			this.hide = vi.fn();
			dialogs.push(this);
		}
	}
	const xcall = vi.fn(() => Promise.resolve({}));
	const loaded = runDeskScript("serial_warranty.js", { frappe: { xcall } });
	loaded.frappe.ui.Dialog = Dialog;
	return { ...loaded, dialogs, xcall };
}

const form = (doc = {}) => ({
	doc: { name: "SN-1", customer: "Jane Alvarez", warranty_expiry_date: "2027-01-01", ...doc },
	is_new: () => false,
	add_custom_button: vi.fn(),
	reload_doc: vi.fn(),
});

const labels = (frm) => frm.add_custom_button.mock.calls.map(([label, , group]) => [label, group]);

describe("the Warranty buttons of a Serial No", () => {
	it("offers a transfer and a void on an owned unit with a warranty", () => {
		const { sandbox } = load();
		const frm = form();
		sandbox.hub_erp.service.add_warranty_buttons(frm);
		expect(labels(frm)).toEqual([
			["Transfer to New Owner", "Warranty"],
			["Void Warranty", "Warranty"],
		]);
	});

	it("offers no void once the unit has no warranty left", () => {
		const { sandbox } = load();
		const frm = form({ warranty_expiry_date: null });
		sandbox.hub_erp.service.add_warranty_buttons(frm);
		expect(labels(frm)).toEqual([["Transfer to New Owner", "Warranty"]]);
	});

	it("offers no transfer on a unit with no owner", () => {
		const { sandbox } = load();
		const frm = form({ customer: null });
		sandbox.hub_erp.service.add_warranty_buttons(frm);
		expect(labels(frm)).toEqual([["Void Warranty", "Warranty"]]);
	});

	it("offers nothing on a unit that is not saved", () => {
		const { sandbox } = load();
		const frm = { ...form(), is_new: () => true };
		sandbox.hub_erp.service.add_warranty_buttons(frm);
		expect(frm.add_custom_button).not.toHaveBeenCalled();
	});
});

describe("the dialogs", () => {
	it("Transfer asks for the new owner and a reason, and sends both with the unit", async () => {
		const { sandbox, dialogs, xcall } = load();
		const frm = form();
		sandbox.hub_erp.service.add_warranty_buttons(frm);
		frm.add_custom_button.mock.calls[0][1]();
		const [dialog] = dialogs;
		expect(dialog.fields.map((field) => field.fieldname)).toEqual(["to_customer", "reason"]);
		await dialog.primary_action({ to_customer: "Ken Wu", reason: "Sold on" });
		expect(xcall).toHaveBeenCalledWith("hub_erp.service.transfer.transfer_unit", {
			serial_no: "SN-1",
			to_customer: "Ken Wu",
			reason: "Sold on",
		});
		expect(frm.reload_doc).toHaveBeenCalled();
	});

	it("the new owner cannot be the owner it has", () => {
		const { sandbox, dialogs } = load();
		const frm = form();
		sandbox.hub_erp.service.add_warranty_buttons(frm);
		frm.add_custom_button.mock.calls[0][1]();
		expect(dialogs[0].fields[0].get_query()).toEqual({ filters: { name: ["!=", "Jane Alvarez"] } });
	});

	it("Void asks only for a reason", async () => {
		const { sandbox, dialogs, xcall } = load();
		const frm = form();
		sandbox.hub_erp.service.add_warranty_buttons(frm);
		frm.add_custom_button.mock.calls[1][1]();
		const [dialog] = dialogs;
		expect(dialog.fields.map((field) => field.fieldname)).toEqual(["reason"]);
		await dialog.primary_action({ reason: "Bought used" });
		expect(xcall).toHaveBeenCalledWith("hub_erp.service.transfer.void_warranty", {
			serial_no: "SN-1",
			reason: "Bought used",
		});
	});
});
