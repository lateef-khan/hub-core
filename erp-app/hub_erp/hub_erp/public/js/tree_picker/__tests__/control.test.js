import { describe, expect, it, vi } from "vitest";
import { install } from "../control.js";

// The framework's make_control picks a control by the field's type. The tree picker takes every Link field of a form (and of
// the rows of a form's tables) whose list is a tree, and every Table MultiSelect field of a form whose child table links to
// a tree, and leaves every other field to the framework.
function load({ trees = ["Warehouse", "Item Group", "Issue Type"], args = {} } = {}) {
	class ControlLink {
		constructor(opts) {
			this.opts = opts;
			this.df = opts.df;
		}
		get_options() {
			return this.df.options;
		}
		get_search_args(txt) {
			return { txt, doctype: this.get_options(), ...args };
		}
		on_input() {
			this.stock_list_shown = true;
		}
	}
	// The framework's Table MultiSelect is its Link control whose list is the child table's Link field's (table_multiselect.js).
	class ControlTableMultiSelect extends ControlLink {
		get_options() {
			return META[this.df.options].fields.find((df) => df.fieldtype === "Link").options;
		}
	}
	const stock = vi.fn((opts) => ({ stock: opts }));
	const frappe = {
		boot: { hub_tree_doctypes: trees },
		get_meta: (doctype) => META[doctype],
		ui: { form: { ControlLink, ControlTableMultiSelect, make_control: stock } },
	};
	const panel = { open: vi.fn() };

	install(frappe, () => panel);

	return { make: frappe.ui.form.make_control, stock, ControlLink, ControlTableMultiSelect, panel };
}

// The child tables of two Table MultiSelect fields: one links to a tree, one does not.
const META = {
	"Case Issue Type": { fields: [{ fieldname: "issue_type", fieldtype: "Link", options: "Issue Type" }] },
	"Case Tag": { fields: [{ fieldname: "tag", fieldtype: "Link", options: "Tag" }] },
};

const FRM = { doctype: "Issue" };
const link = (options) => ({ fieldname: "target", fieldtype: "Link", options });
const multi = (options) => ({ fieldname: "targets", fieldtype: "Table MultiSelect", options });

describe("tree picker control", () => {
	it("gives a Link field to a tree list, in a form, the tree picker: still a Link control, with the same options", () => {
		const { make, stock, ControlLink } = load();
		const opts = { df: link("Warehouse"), frm: FRM };

		const control = make(opts);

		expect(control).toBeInstanceOf(ControlLink);
		expect(control.opts).toBe(opts);
		expect(stock).not.toHaveBeenCalled();
	});

	it("does the same for a field of a row in a form's table", () => {
		const { make, ControlLink } = load();

		expect(make({ df: link("Item Group"), frm: FRM, grid: {}, grid_row: {} })).toBeInstanceOf(ControlLink);
	});

	it("gives a Table MultiSelect field whose child table links to a tree the tree picker: still the framework's multi-select", () => {
		const { make, stock, ControlTableMultiSelect } = load();
		const opts = { df: multi("Case Issue Type"), frm: FRM };

		const control = make(opts);

		expect(control).toBeInstanceOf(ControlTableMultiSelect);
		expect(control.opts).toBe(opts);
		expect(stock).not.toHaveBeenCalled();
	});

	it("hands a picked node to the framework's own multi-select, which adds it as a chip, and marks no row of the tree as the value", () => {
		const { make } = load();
		const control = make({ df: multi("Case Issue Type"), frm: FRM });
		control.value = [{ issue_type: "Billing" }];
		control.panel = { close: vi.fn() };
		control.$input = { val: vi.fn() };
		control.parse_validate_and_set_in_model = vi.fn();
		control.show_link_and_clear_buttons = vi.fn();

		control.pick_tree_value("Refund");

		expect(control.parse_validate_and_set_in_model).toHaveBeenCalledWith("Refund");
		expect(control.panel.close).toHaveBeenCalled();
		expect(control.tree_selected()).toBeNull();
	});

	it.each([
		["a Link field to a list that is not a tree", { df: link("Customer"), frm: FRM }],
		["a Table MultiSelect field whose child table links to a list that is not a tree", { df: multi("Case Tag"), frm: FRM }],
		["a Table MultiSelect field outside a form", { df: multi("Case Issue Type") }],
		["a Link field outside a form, such as the list's filter row", { df: link("Warehouse") }],
		["a field of another type", { df: { fieldname: "notes", fieldtype: "Data", options: "Warehouse" }, frm: FRM }],
	])("leaves %s to the framework", (_name, opts) => {
		const { make, stock } = load();

		expect(make(opts)).toEqual({ stock: opts });
	});

	it("leaves every field to the framework when the boot has no list of trees", () => {
		const { make, stock } = load({ trees: null });
		const opts = { df: link("Warehouse"), frm: FRM };

		expect(make(opts)).toEqual({ stock: opts });
		expect(stock).toHaveBeenCalledWith(opts);
	});

	it("opens the tree when the person types", () => {
		const { make, panel } = load();
		const control = make({ df: link("Warehouse"), frm: FRM });

		control.on_input();

		expect(panel.open).toHaveBeenCalled();
		expect(control.stock_list_shown).toBeUndefined();
	});

	it("keeps the framework's flat list for a field whose query is a server method (set_query with `query`)", () => {
		const { make, panel } = load({ args: { query: "erpnext.controllers.queries.warehouse_query" } });
		const control = make({ df: link("Warehouse"), frm: FRM });

		control.on_input();

		expect(control.stock_list_shown).toBe(true);
		expect(panel.open).not.toHaveBeenCalled();
	});
});
