import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// Frappe's make_control picks the control by field type ("Control" + type). The script must hand a Data field with the option
// Phone to Frappe's ControlPhone, in a form and in the grid rows of a form (both pass `frm`), and leave everything else to it.
function load({ with_phone_control = true } = {}) {
	class ControlPhone {
		constructor(opts) {
			this.opts = opts;
		}
	}
	const stock = vi.fn((opts) => ({ stock: opts }));
	const form = { make_control: stock };
	if (with_phone_control) form.ControlPhone = ControlPhone;
	const { frappe } = runDeskScript(["phone_control.js"], { frappe: { ui: { form } } });

	return { make: frappe.ui.form.make_control, stock, ControlPhone };
}

const FRM = { doctype: "Contact" };
const field = (fieldtype, options) => ({ fieldname: "phone", fieldtype, options });

describe("phone_control", () => {
	it("shows a Data field with the option Phone in a form as Frappe's Phone control, given the same options", () => {
		const { make, stock, ControlPhone } = load();
		const opts = { df: field("Data", "Phone"), frm: FRM };

		const control = make(opts);

		expect(control).toBeInstanceOf(ControlPhone);
		expect(control.opts).toBe(opts);
		expect(stock).not.toHaveBeenCalled();
	});

	it("does the same for the field of a row in a form's table, which Frappe makes with the form too", () => {
		const { make, ControlPhone } = load();

		expect(make({ df: field("Data", "Phone"), frm: FRM, grid: {}, grid_row: {} })).toBeInstanceOf(ControlPhone);
	});

	it.each([
		["a Data field with another option", field("Data", "Email")],
		["a Data field with no option", field("Data")],
		["a field of the type Phone, which Frappe already shows so", field("Phone")],
		["a Select field whose options include the word Phone", field("Select", "Phone")],
	])("leaves %s to Frappe", (_name, df) => {
		const { make, stock } = load();
		const opts = { df, frm: FRM };

		expect(make(opts)).toEqual({ stock: opts });
		expect(stock).toHaveBeenCalledWith(opts);
	});

	it("leaves a box outside a form, such as the list's filter row and a dialog, to Frappe: a filter is typed text, not a number", () => {
		const { make } = load();
		const opts = { df: field("Data", "Phone") };

		expect(make(opts)).toEqual({ stock: opts });
	});

	it("leaves the field to Frappe when this Frappe has no Phone control", () => {
		const { make } = load({ with_phone_control: false });
		const opts = { df: field("Data", "Phone"), frm: FRM };

		expect(make(opts)).toEqual({ stock: opts });
	});
});
