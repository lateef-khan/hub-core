import { describe, expect, it, vi } from "vitest";
import { install } from "../control.js";

// Frappe's make_control picks a control by the field's type. The tree picker takes every Link field of a form (and of
// the rows of a form's tables) whose list is a tree, and leaves every other field to Frappe.
function load({ trees = ["Warehouse", "Item Group"], args = {} } = {}) {
	class ControlLink {
		constructor(opts) {
			this.opts = opts;
			this.df = opts.df;
		}
		get_search_args(txt) {
			return { txt, doctype: this.df.options, ...args };
		}
		on_input() {
			this.stock_list_shown = true;
		}
	}
	const stock = vi.fn((opts) => ({ stock: opts }));
	const frappe = { boot: { hub_tree_doctypes: trees }, ui: { form: { ControlLink, make_control: stock } } };
	const panel = { open: vi.fn() };

	install(frappe, () => panel);

	return { make: frappe.ui.form.make_control, stock, ControlLink, panel };
}

const FRM = { doctype: "Issue" };
const link = (options) => ({ fieldname: "target", fieldtype: "Link", options });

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

	it.each([
		["a Link field to a list that is not a tree", { df: link("Customer"), frm: FRM }],
		["a Link field outside a form, such as the list's filter row", { df: link("Warehouse") }],
		["a field of another type", { df: { fieldname: "notes", fieldtype: "Data", options: "Warehouse" }, frm: FRM }],
	])("leaves %s to Frappe", (_name, opts) => {
		const { make, stock } = load();

		expect(make(opts)).toEqual({ stock: opts });
	});

	it("leaves every field to Frappe when the boot has no list of trees", () => {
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

	it("keeps Frappe's flat list for a field whose query is a server method (set_query with `query`)", () => {
		const { make, panel } = load({ args: { query: "erpnext.controllers.queries.warehouse_query" } });
		const control = make({ df: link("Warehouse"), frm: FRM });

		control.on_input();

		expect(control.stock_list_shown).toBe(true);
		expect(panel.open).not.toHaveBeenCalled();
	});
});
