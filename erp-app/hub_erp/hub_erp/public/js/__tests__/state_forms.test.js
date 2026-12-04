import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// state_forms.js with the list of state boxes in the boot, as state_list/fields.py puts it there, and the helper of state_box.js
// as a spy: what this file decides is which boxes the helper gets, each with its country. QuickEntryForm of the framework version 16 draws its
// dialog in `render_dialog`; the ERP's Customer Quick Entry has `state` and `country_address` boxes.
const LISTED = {
	Address: { state: "country" },
	"Tax Rule": { billing_state: "billing_country", shipping_state: "shipping_country" },
	"Shipping Stop": { state: "country" },
};

function load(listed = LISTED) {
	class QuickEntryForm {
		constructor(doctype, fieldnames) {
			this.doctype = doctype;
			this.fieldnames = fieldnames;
		}

		render_dialog() {
			this.fields_dict = Object.fromEntries(this.fieldnames.map((name) => [name, { df: { fieldname: name } }]));
			return "drawn";
		}
	}

	const use = vi.fn();
	const form_handlers = {};
	const on = (doctype, events) => (form_handlers[doctype] = { ...form_handlers[doctype], ...events });
	runDeskScript("state_forms.js", {
		frappe: { boot: { hub_state_fields: listed }, ui: { form: { on, QuickEntryForm } } },
		globals: { hub_erp: { state_box: { use } } },
	});

	return { use, form_handlers, QuickEntryForm };
}

describe("state_forms", () => {
	it("turns each listed box of a listed form, with its own country, when the form is set up", () => {
		const { use, form_handlers } = load();
		const frm = { doctype: "Tax Rule", layout: { name: "Tax Rule's layout" } };

		form_handlers["Tax Rule"].setup(frm);

		expect(use.mock.calls).toEqual([
			[frm.layout, "billing_state", "billing_country"],
			[frm.layout, "shipping_state", "shipping_country"],
		]);
	});

	it("turns a listed table row's boxes in that row's form", () => {
		const { use, form_handlers } = load();
		const layout = { name: "the row's form" };
		const frm = { doctype: "Delivery Trip", cur_grid: { doc: { name: "row-1" }, grid_form: { layout } } };

		form_handlers["Shipping Stop"].form_render(frm, "Shipping Stop", "row-1");

		expect(use).toHaveBeenCalledWith(layout, "state", "country");
	});

	it("turns the listed boxes of a listed DocType's Quick Entry, and keeps what the framework's render_dialog gives", () => {
		const { use, QuickEntryForm } = load();
		const dialog = new QuickEntryForm("Address", ["address_line1", "state", "country"]);

		expect(dialog.render_dialog()).toBe("drawn");
		expect(use).toHaveBeenCalledWith(dialog, "state", "country");
	});

	it("pairs the state of the ERP's Customer Quick Entry with its country_address box", () => {
		const { use, QuickEntryForm } = load();
		const dialog = new QuickEntryForm("Customer", ["customer_name", "state", "country_address"]);

		dialog.render_dialog();

		expect(use.mock.calls).toEqual([[dialog, "state", "country_address"]]);
	});

	it("turns nothing in the Quick Entry of a DocType off the list with no address", () => {
		const { use, QuickEntryForm } = load();

		new QuickEntryForm("Item", ["item_code", "state"]).render_dialog();

		expect(use).not.toHaveBeenCalled();
	});
});
