import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// Desk's `__` fills {0}, {1}...
const fill = (text, args = []) => text.replace(/\{(\d+)\}/g, (_, index) => args[index]);

// The billing summary (hub_erp.service.billing) never answers here, so only the visit button is added.
function refreshed(doc, frappe = {}) {
	const add_custom_button = vi.fn();
	const service = { show_coverage: vi.fn().mockResolvedValue(undefined), show_case_path: vi.fn() };
	const { form_handlers } = runDeskScript("warranty_claim.js", {
		globals: { __: fill, hub_erp: { service } },
		frappe: { xcall: vi.fn(() => new Promise(() => {})), ...frappe },
	});
	const frm = {
		doc,
		fields_dict: { parts: { grid: { add_custom_button } } },
		is_new: () => false,
		is_dirty: () => false,
		set_df_property: vi.fn(),
		add_custom_button: vi.fn(),
	};
	form_handlers["Warranty Claim"].refresh(frm);
	frm.grid_button = add_custom_button;
	frm.service = service;
	return frm;
}

describe("the visit button of a Warranty Claim", () => {
	it("is named Book visit, a button of the top bar, for a claim that is still open", () => {
		const frm = refreshed({ status: "Open", serial_no: "SN-1" });
		expect(frm.add_custom_button).toHaveBeenCalledOnce();
		const [label, , group] = frm.add_custom_button.mock.calls[0];
		expect([label, group]).toEqual(["Book visit", undefined]);
	});

	it("shows the case path bar", () => {
		const frm = refreshed({ status: "Open", serial_no: "SN-1" });
		expect(frm.service.show_case_path).toHaveBeenCalledWith(frm);
	});

	it.each(["Closed", "Cancelled"])("is not offered for a %s claim", (status) => {
		expect(refreshed({ status, serial_no: "SN-1" }).add_custom_button).not.toHaveBeenCalled();
	});

	it("opens the visit that the server makes from this claim", () => {
		const open_mapped_doc = vi.fn();
		const frm = refreshed({ status: "Open" }, { model: { open_mapped_doc } });
		frm.add_custom_button.mock.calls[0][1]();
		expect(open_mapped_doc).toHaveBeenCalledWith({ method: "hub_erp.service.visits.make_task", frm });
	});
});

describe("Pick items on the Items table of a Warranty Claim", () => {
	it("puts a Pick items button on the table", () => {
		const frm = refreshed({ status: "Open", serial_no: "SN-1" });
		expect(frm.grid_button).toHaveBeenCalledOnce();
		expect(frm.grid_button.mock.calls[0][0]).toBe("Pick items");
	});

	it("opens the item picker on the claim's serial and customer, and fills the table with the picks, with no UOM", async () => {
		const pick = vi.fn();
		const add_to_table = vi.fn();
		const service = { show_coverage: vi.fn().mockResolvedValue(undefined), show_case_path: vi.fn() };
		const { form_handlers } = runDeskScript("warranty_claim.js", {
			globals: { __: fill, hub_erp: { service, item_explorer: { pick, add_to_table } } },
			frappe: { xcall: vi.fn(() => new Promise(() => {})), require: vi.fn().mockResolvedValue(), msgprint: vi.fn() },
		});
		const button = vi.fn();
		const frm = {
			doc: { name: "SER-WRN-1", status: "Open", serial_no: "SN-1", customer: "Jane Alvarez", parts_covered: 1 },
			fields_dict: { parts: { grid: { add_custom_button: button } } },
			is_new: () => false,
			is_dirty: () => false,
			set_df_property: vi.fn(),
			add_custom_button: vi.fn(),
		};
		form_handlers["Warranty Claim"].refresh(frm);
		await button.mock.calls[0][1]();
		await vi.waitFor(() => expect(pick).toHaveBeenCalled());
		expect(pick.mock.calls[0][0]).toMatchObject({
			title: "Pick items · SER-WRN-1",
			serial_no: "SN-1",
			customer: "Jane Alvarez",
			quote_args: { parts_covered: 1 },
			primary_label: "Add to Items",
		});
		const picks = [{ item_code: "P-BELT", qty: 1 }];
		const dialog = { hide: vi.fn() };
		pick.mock.calls[0][0].onDone(picks, dialog);
		expect(dialog.hide).toHaveBeenCalled();
		expect(add_to_table).toHaveBeenCalledWith(frm, picks, { table_field: "parts", uom_field: null });
	});

	it.each(["Closed", "Cancelled"])("says a %s claim takes no items", (status) => {
		const msgprint = vi.fn();
		const frm = refreshed({ name: "SER-WRN-1", status }, { msgprint });
		frm.grid_button.mock.calls[0][1]();
		expect(msgprint).toHaveBeenCalledWith(`SER-WRN-1 is ${status}.`);
	});
});

describe("a new row of the Items table", () => {
	function added(parts_covered) {
		const set_value = vi.fn();
		const { form_handlers } = runDeskScript("warranty_claim.js", {
			globals: { hub_erp: { service: {} } },
			frappe: { model: { set_value } },
		});
		// Desk runs the add event of a table from the handlers of the child DocType.
		form_handlers["Warranty Claim Part"].parts_add({ doc: { parts_covered } }, "Warranty Claim Part", "row-1");
		return set_value;
	}

	it("starts Covered when the claim's Parts Covered is set", () => {
		expect(added(1)).toHaveBeenCalledWith("Warranty Claim Part", "row-1", "covered", 1);
	});

	it("starts not Covered when it is not", () => {
		expect(added(0)).toHaveBeenCalledWith("Warranty Claim Part", "row-1", "covered", 0);
	});

	function picked(item_code, answer) {
		const set_value = vi.fn();
		const xcall = vi.fn().mockResolvedValue(answer);
		const locals = { "Warranty Claim Part": { "row-1": { item_code } } };
		const { form_handlers } = runDeskScript("warranty_claim.js", {
			globals: { hub_erp: { service: {} }, locals },
			frappe: { model: { set_value }, xcall },
		});
		const frm = { doc: { serial_no: "SN-1", complaint_date: "2026-10-21", parts_covered: 0 } };
		return { set_value, xcall, locals, run: () => form_handlers["Warranty Claim Part"].item_code(frm, "Warranty Claim Part", "row-1") };
	}

	it("is Covered as the unit's coverage says of its item's component once the item is picked", async () => {
		const row = picked("P-MOTOR", { warranty_component: "Motor", covered: 1 });
		await row.run();
		expect(row.xcall).toHaveBeenCalledWith("hub_erp.service.claims.part_coverage", {
			serial_no: "SN-1",
			item_code: "P-MOTOR",
			on_date: "2026-10-21",
			parts_covered: 0,
		});
		expect(row.set_value).toHaveBeenCalledWith("Warranty Claim Part", "row-1", { warranty_component: "Motor", covered: 1 });
	});

	it("drops a slow answer for an item that has since been changed", async () => {
		const row = picked("P-MOTOR", { warranty_component: "Motor", covered: 1 });
		const running = row.run();
		row.locals["Warranty Claim Part"]["row-1"].item_code = "P-BELT";
		await running;
		expect(row.set_value).not.toHaveBeenCalled();
	});
});

describe("the billing buttons of a Warranty Claim", () => {
	const flush = () => new Promise((resolve) => setTimeout(resolve));
	const SUMMARY = { to_order: 2, can_invoice: true, to_receive: 0, to_send_out: 0, currency: "USD" };
	const buttonsOf = async (summary) => {
		const frm = refreshed({ name: "WC-1", status: "Open" }, { xcall: vi.fn().mockResolvedValue(summary) });
		await flush();
		return frm.add_custom_button.mock.calls.map(([label, , group]) => [label, group]);
	};

	it("puts Make Sales Order in the top bar and keeps the Quotation and the Invoice under Create", async () => {
		expect(await buttonsOf(SUMMARY)).toEqual([
			["Book visit", undefined],
			["Make Quotation", "Create"],
			["Make Sales Order", undefined],
			["Make Sales Invoice", "Create"],
		]);
	});

	it("offers no order when every item is on one", async () => {
		expect(await buttonsOf({ ...SUMMARY, to_order: 0, can_invoice: false })).toEqual([["Book visit", undefined]]);
	});
});
