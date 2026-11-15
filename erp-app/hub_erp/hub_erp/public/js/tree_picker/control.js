// License: MIT
// The tree picker on every Link field of a Desk form whose list is a tree (Warehouse, Item Group, Territory, Customer
// Group, Issue Type once it is one...). It changes only the list under the box: the field is still Frappe's Link control,
// so its value, its check, its link title, `fetch_from`, `set_query`, "Create a new ..." and "Advanced Search" are
// Frappe's own. No Frappe file changes.
//
// This leans on `frappe.ui.form.make_control` choosing the control by the field type, and on a form and the rows of
// its tables passing `frm` to it (Frappe 16, public/js/frappe/form/controls/control.js), as phone_control.js does. A
// box outside a form (the list's filter row, a dialog) keeps the flat list. When Frappe is upgraded, open an Issue,
// click its Warehouse field and check the tree opens under it.
//
// `makePanel(control)` makes the list under the box (panel.js); a test passes a fake one.

export function install(frappe, makePanel) {
	const make_control = frappe.ui.form.make_control;
	let TreeLink = null;

	frappe.ui.form.make_control = (opts) => {
		const { df, frm } = opts;
		const trees = frappe.boot?.hub_tree_doctypes;
		const is_tree_link = frm && df.fieldtype === "Link" && Array.isArray(trees) && trees.includes(df.options);

		if (!is_tree_link) return make_control(opts);

		TreeLink ||= defineControl(frappe, makePanel);
		return new TreeLink(opts);
	};
}

function defineControl(frappe, makePanel) {
	return class ControlTreeLink extends frappe.ui.form.ControlLink {
		make_input() {
			super.make_input();

			// Before Frappe's own keys on the box (Awesomplete's), which do nothing while its list is closed.
			this.input.addEventListener("keydown", (event) => this.tree_key(event), true);
			// Frappe's own handler opens its list only when the box is empty, and only after a 500 ms wait.
			this.$input.on("focus", () => this.uses_tree() && this.open_tree());
			this.$input.on("input", () => this.uses_tree() && this.open_tree());
			this.$input.on("blur", () => {
				// A click in the list keeps the focus in the box (panel.js), so a blur is the person leaving the field.
				setTimeout(() => document.activeElement !== this.input && this.panel?.close(), 250);
			});
		}

		// A field whose `set_query` names a server method keeps Frappe's flat list: only that method knows its rows.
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

		// What a pick does, as Frappe's own list does on a pick (link.js "awesomplete-select").
		pick_tree_value(name) {
			if (this.df.remember_last_selected_value) frappe.boot.user.last_selected_values[this.df.options] = name;

			this.panel.close();
			this.$input.val(name);
			this.parse_validate_and_set_in_model(name);
			this.show_link_and_clear_buttons();
		}

		// The rows under the tree, the same as Frappe's list ends with (link.js `on_input`), in the same order.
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

		// Frappe's line that says which filters the list has, or null.
		async tree_filter_note(filters) {
			if (this.df.filter_description) return this.df.filter_description;
			return filters && Object.keys(filters).length ? this.get_filter_description(filters) : null;
		}
	};
}
