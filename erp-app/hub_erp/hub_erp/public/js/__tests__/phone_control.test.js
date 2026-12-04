import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The framework's make_control picks the control by field type ("Control" + type). The script must hand a Data field with the option
// Phone to the framework's ControlPhone, in a form and in the grid rows of a form (both pass `frm`), and leave everything else to it.
function load({ with_phone_control = true } = {}) {
	class ControlPhone {
		constructor(opts) {
			this.opts = opts;
			// The framework's constructor builds the wrapper and stamps it with the field's own type ("Data" here).
			this.attrs = { "data-fieldtype": opts.df.fieldtype };
			this.$wrapper = { attr: (name, value) => (this.attrs[name] = value) };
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
	it("shows a Data field with the option Phone in a form as the framework's Phone control, given the same options", () => {
		const { make, stock, ControlPhone } = load();
		const opts = { df: field("Data", "Phone"), frm: FRM };

		const control = make(opts);

		expect(control).toBeInstanceOf(ControlPhone);
		expect(control.opts).toBe(opts);
		expect(stock).not.toHaveBeenCalled();
	});

	it("marks the box's wrapper as a Phone field, the type the framework's own style for the flag inside the box is keyed on", () => {
		const { make } = load();

		const control = make({ df: field("Data", "Phone"), frm: FRM });

		expect(control.attrs["data-fieldtype"]).toBe("Phone");
	});

	it("does the same for the field of a row in a form's table, which the framework makes with the form too", () => {
		const { make, ControlPhone } = load();

		expect(make({ df: field("Data", "Phone"), frm: FRM, grid: {}, grid_row: {} })).toBeInstanceOf(ControlPhone);
	});

	it.each([
		["a Data field with another option", field("Data", "Email")],
		["a Data field with no option", field("Data")],
		["a field of the type Phone, which the framework already shows so", field("Phone")],
		["a Select field whose options include the word Phone", field("Select", "Phone")],
	])("leaves %s to the framework", (_name, df) => {
		const { make, stock } = load();
		const opts = { df, frm: FRM };

		expect(make(opts)).toEqual({ stock: opts });
		expect(stock).toHaveBeenCalledWith(opts);
	});

	it("leaves a box outside a form, such as the list's filter row and a dialog, to the framework: a filter is typed text, not a number", () => {
		const { make } = load();
		const opts = { df: field("Data", "Phone") };

		expect(make(opts)).toEqual({ stock: opts });
	});

	it("leaves the field to the framework when this framework version has no Phone control", () => {
		const { make } = load({ with_phone_control: false });
		const opts = { df: field("Data", "Phone"), frm: FRM };

		expect(make(opts)).toEqual({ stock: opts });
	});
});
