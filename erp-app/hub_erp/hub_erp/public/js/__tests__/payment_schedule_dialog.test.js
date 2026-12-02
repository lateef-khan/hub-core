import { describe, expect, it } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The framework's grid_row.js draws the row pencil only when the table's `in_place_edit` is false, so `true` is what hides it.
function open_dialog(fields) {
	class Dialog {
		constructor(opts) {
			this.opts = opts;
		}
	}
	const { frappe } = runDeskScript(["payment_schedule_dialog.js"], { frappe: { ui: { Dialog } } });

	return new frappe.ui.Dialog({ title: "Dialog", fields }).opts.fields;
}

describe("the Select Payment Schedule dialog of a Payment Request", () => {
	it("shows its Payment Schedules table with in-place editing, so its rows have no pencil", () => {
		const [table] = open_dialog([{ fieldname: "payment_schedules", fieldtype: "Table", in_place_edit: false }]);

		expect(table.in_place_edit).toBe(true);
	});

	it("leaves a table with another name and a field of another type alone", () => {
		const fields = [
			{ fieldname: "items", fieldtype: "Table", in_place_edit: false },
			{ fieldname: "payment_schedules", fieldtype: "Data" },
		];

		expect(open_dialog(fields)).toEqual([
			{ fieldname: "items", fieldtype: "Table", in_place_edit: false },
			{ fieldname: "payment_schedules", fieldtype: "Data" },
		]);
	});

	it("still opens a dialog that has no fields", () => {
		expect(open_dialog(undefined)).toBeUndefined();
	});
});
