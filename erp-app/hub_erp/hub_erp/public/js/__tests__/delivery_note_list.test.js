import { describe, expect, it } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The ERP's own list settings of Delivery Note (delivery_note_list.js of the ERP version 16.50), as far as they matter here.
const ERPNEXT = {
	add_fields: ["customer", "per_billed", "status"],
	get_indicator: (doc) => (doc.per_billed === 0 ? ["To Bill", "orange", "per_billed,=,0|docstatus,=,1"] : undefined),
};

function settings() {
	const { frappe } = runDeskScript("delivery_note_list.js", { frappe: { listview_settings: { "Delivery Note": { ...ERPNEXT } } } });
	return frappe.listview_settings["Delivery Note"];
}

describe("a Delivery Note's title", () => {
	it("says Pick sheet for the draft that Print pick sheets made, and the list filters by it", () => {
		expect(settings().get_indicator({ docstatus: 0, ship_queue_scan: 1 })).toEqual([
			"Pick sheet",
			"orange",
			"ship_queue_scan,=,1|docstatus,=,0",
		]);
	});

	it("still says Draft for a draft made any other way", () => {
		expect(settings().get_indicator({ docstatus: 0, ship_queue_scan: 0 })).toEqual(["Draft", "red", "docstatus,=,0"]);
	});

	it("says what the ERP says once the note is submitted, pick sheet or not", () => {
		expect(settings().get_indicator({ docstatus: 1, ship_queue_scan: 1, per_billed: 0 })).toEqual([
			"To Bill",
			"orange",
			"per_billed,=,0|docstatus,=,1",
		]);
	});

	// The framework puts its own "Draft" before the list's title unless the list says it has one for a draft.
	it("gives the draft title itself, so the framework's Draft does not hide Pick sheet", () => {
		expect(settings().has_indicator_for_draft).toBe(1);
	});

	it("asks the list for the mark it reads, with the ERP's fields", () => {
		expect(settings().add_fields).toEqual(["customer", "per_billed", "status", "ship_queue_scan"]);
	});
});
