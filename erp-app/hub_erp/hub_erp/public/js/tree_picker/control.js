// License: MIT
// The tree picker on every Link field of a Desk form whose list is a tree (Warehouse, Item Group, Territory, Customer
// Group, Issue Type...), and on every Table MultiSelect field of a form whose child table's Link field points at a tree (a
// case's Issue Type). It changes only the list under the box: the field is still the framework's Link or Table MultiSelect
// control, so its value, its chips, its check, its link title, `fetch_from`, `set_query`, "Create a new ..." and "Advanced
// Search" are the framework's own. No framework file changes.
//
// This leans on `frappe.ui.form.make_control` choosing the control by the field type, and on a form and the rows of
// its tables passing `frm` to it (the framework version 16, public/js/frappe/form/controls/control.js), as phone_control.js does. A
// box outside a form (the list's filter row, a dialog) keeps the flat list. When the framework is upgraded, open an Issue,
// click its Warehouse field and its Issue Type field, and check the tree opens under each.
//
// `makePanel(control)` makes the list under the box (panel.js); a test passes a fake one.

// The framework control each kind of field is, by field type.
const BASES = { Link: "ControlLink", "Table MultiSelect": "ControlTableMultiSelect" };

export function install(frappe, makePanel) {
	const make_control = frappe.ui.form.make_control;
	const controls = {};

	frappe.ui.form.make_control = (opts) => {
		const { df, frm } = opts;
		const trees = frappe.boot?.hub_tree_doctypes;
		const base = BASES[df.fieldtype];
		const is_tree = frm && base && Array.isArray(trees) && trees.includes(pickedDoctype(frappe, df));

		if (!is_tree) return make_control(opts);

		controls[base] ||= defineControl(frappe, makePanel, frappe.ui.form[base]);
		return new controls[base](opts);
	};
}

// The DocType a field picks from: a Link's options, or a Table MultiSelect's child table's Link field's, read as the framework's own
// control reads it (table_multiselect.js `get_link_field`).
function pickedDoctype(frappe, df) {
	if (df.fieldtype === "Link") return df.options;

	const fields = frappe.get_meta?.(df.options)?.fields || [];
	return fields.find((field) => field.fieldtype === "Link")?.options;
}

function defineControl(frappe, makePanel, Base) {
	return class ControlTree extends Base {
		make_input() {
			super.make_input();

			// Before the framework's own keys on the box (Awesomplete's), which do nothing while its list is closed.
			this.input.addEventListener("keydown", (event) => this.tree_key(event), true);
			// The framework's own handler opens its list only when the box is empty, and only after a 500 ms wait.
			this.$input.on("focus", () => this.uses_tree() && this.open_tree());
			this.$input.on("input", () => this.uses_tree() && this.open_tree());
			this.$input.on("blur", () => {
				// A click in the list keeps the focus in the box (panel.js), so a blur is the person leaving the field.
				setTimeout(() => document.activeElement !== this.input && this.panel?.close(), 250);
			});
		}

		// A field whose `set_query` names a server method keeps the framework's flat list: only that method knows its rows.
		uses_tree() {
			const args = this.get_search_args("");
			return !!args && !args.query;
		}

		on_input(event) {
			if (!this.uses_tree()) return super.on_input(event);

			this.open_tree();
		}

		open_tree() {
			this.panel ||= makePanel(this);
			this.panel.open(this.search_text());
		}

		// What the person typed. The box showing the field's own value means "nothing typed yet": the whole tree shows.
		search_text() {
			if (!this.$input) return "";

			const text = this.$input.val() || "";
			return text && this.get_input_value() === this.value ? "" : text;
		}

		tree_key(event) {
			if (!this.panel?.is_open() || !this.panel.key(event)) return;

			event.preventDefault();
			event.stopImmediatePropagation();
		}

		// The value whose row has a check in the tree: a Link's value. A Table MultiSelect's value is its rows, so none has one.
		tree_selected() {
			return typeof this.value === "string" ? this.value || null : null;
		}

		// What a pick does, as the framework's own list does on a pick (link.js "awesomplete-select"). A Table MultiSelect's own
		// `parse` adds the name as a new row (a chip) and empties the box (table_multiselect.js).
		pick_tree_value(name) {
			if (this.df.remember_last_selected_value) frappe.boot.user.last_selected_values[this.get_options()] = name;

			this.panel.close();
			this.$input.val(name);
			this.parse_validate_and_set_in_model(name);
			this.show_link_and_clear_buttons();
		}

		// The rows under the tree, the same as the framework's list ends with (link.js `on_input`), in the same order.
		tree_actions() {
			const doctype = this.get_options();
			const actions = [];

			if (!this.df.only_select && frappe.model.can_create(doctype)) {
				actions.push({ key: "create", icon: "plus", label: __("Create a new {0}", [__(doctype)]), run: () => this.new_doc() });
			}

			for (const option of frappe.ui.form.ControlLink.link_options?.(this) || []) {
				actions.push({ key: `option:${option.value}`, label: option.label, run: () => option.action.apply(this) });
			}

			if (window.locals?.DocType) {
				actions.push({ key: "search", icon: "search", label: __("Advanced Search"), run: () => this.open_advanced_search() });
			}

			return actions;
		}

		// The framework's line that says which filters the list has, or null.
		async tree_filter_note(filters) {
			if (this.df.filter_description) return this.df.filter_description;
			return filters && Object.keys(filters).length ? this.get_filter_description(filters) : null;
		}
	};
}
