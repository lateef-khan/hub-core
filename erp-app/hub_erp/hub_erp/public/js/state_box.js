// License: MIT
// The one Desk helper of the State / Province drop-down (docs/erp-app/state-province.md). `hub_erp.state_box.use(layout, fieldname, country)`
// turns one state box of a form, a table row's form or a dialog into the framework's own Autocomplete control with the states and
// provinces of its country: the box shows the name (Texas) and the field keeps the code (TX). The field type stays Data, so no
// stored value, import or report changes. `country` is where the box's country comes from, as the list of state boxes names it
// (`hub_erp_state_fields`, state_list/fields.py): a field of the same document (the form's, or the table row's own) or of the same
// dialog, or "System Settings" for the site's country. The box finds that country itself and follows its changes, so a form needs
// no wiring of its own. Which boxes get it is the list's choice, read by state_forms.js; this file decides nothing by a field's name.
//
// - No country yet: the box asks for the country first and the country box takes the focus.
// - The country changes: the list is read again, and a state that is not in the new country's list is cleared.
// - What is typed must be a row of the list (by name or by code); anything else is cleared when the person leaves the box.
//
// The list comes from `hub_erp.state_list.api.states` (state_list/api.py). The server checks the state again on every save
// (state_list/validate.py), so a feed or an import cannot save one that is not on the list.
//
// This leans on `replace_field` of the framework version 16, on a form's layout and on a dialog (public/js/frappe/form/layout.js), which makes the
// new control with `frappe.ui.form.make_control`, and so by the field type: the new box's own field type is "Hub State", so the
// control is `frappe.ui.form.ControlHubState`, defined here. A form puts its own field back on the control at its next refresh,
// and the control stays. It leans on ControlAutocomplete's own methods `set_data`, `format_for_input`, `get_input_value` and
// `validate` too. When the framework is upgraded, open an Address, pick a country and check the State box lists its states by name.
(() => {
	const METHOD = "hub_erp.state_list.api.states";
	const SITE_COUNTRY = "System Settings";
	const TYPE = "Hub State";
	const COUNTRY_KEY = "hub_state_country";
	// A country's list changes with a Hub Core release, not while a form is open.
	const KEEP_MS = 10 * 60 * 1000;
	const MAX_ITEMS = 500;

	frappe.provide("hub_erp.state_box");

	// The document a form's box belongs to: a table row's own row (a row of another DocType than the form), else the form's document.
	function documentOf({ frm, doc }) {
		if (doc?.doctype && doc.doctype !== frm.doctype) return { doctype: doc.doctype, doc };

		return { doctype: frm.doctype, doc: frm.doc };
	}

	// Runs `action` after the field's own `change` (or `onchange`) handler.
	function runAfterChange(df, action) {
		const key = df.change ? "change" : "onchange";
		const previous = df[key];
		df[key] = function (...args) {
			const answer = previous?.apply(this, args);
			action();

			return answer;
		};
	}

	// Every state box of a form on screen, for the form's country-change events. A box whose form was closed leaves the set when it is next looked at.
	const live = new Set();
	const watched = new Set();

	// The country of a form or a table row changed (by a person, an import in the form, a picked address): tell each state box of that document.
	function watchFormCountry(doctype, country_field) {
		const key = `${doctype}/${country_field}`;
		if (watched.has(key)) return;

		watched.add(key);
		frappe.model.on(doctype, country_field, (_field, _value, doc) => {
			for (const control of live) {
				if (!control.$wrapper?.get(0)?.isConnected) {
					live.delete(control);
				} else if (control.frm && control.country_name === country_field) {
					const own = documentOf(control);
					if (own.doctype === doctype && own.doc === doc) control.country_changed();
				}
			}
		});
	}

	function defineControl() {
		return class ControlHubState extends frappe.ui.form.ControlAutocomplete {
			// The country comes with the field the box was made with; a form later swaps in its own copy of the field, which lacks it.
			make() {
				this.country_name = this.df[COUNTRY_KEY];

				return super.make();
			}

			make_input() {
				this.loaded = false;
				super.make_input();

				// The framework's own handler opens the list on focus. This one runs first when there is no country to list.
				this.$input.on("focus", () => this.ask_for_country());
				this.watch_country();
				this.load_states();
			}

			// The framework keeps a form's controls when it opens another record of the same DocType, and refreshes them.
			refresh_input() {
				const answer = super.refresh_input();
				if (this.country() !== this.loaded_for) this.load_states();

				return answer;
			}

			get_awesomplete_settings() {
				return { ...super.get_awesomplete_settings(), maxItems: MAX_ITEMS };
			}

			// The country box's value: the site's, the form's or its table row's, or the dialog's.
			country() {
				if (this.country_name === SITE_COUNTRY) return frappe.boot?.sysdefaults?.country || "";
				if (this.frm) return documentOf(this).doc?.[this.country_name] || "";

				return this.layout?.fields_dict?.[this.country_name]?.get_value?.() || "";
			}

			watch_country() {
				if (this.country_name === SITE_COUNTRY) return;

				if (this.frm) {
					live.add(this);
					return watchFormCountry(documentOf(this).doctype, this.country_name);
				}

				// A dialog calls a field's `onchange` (or `change`) after its value is set.
				const country = this.layout?.fields_dict?.[this.country_name];
				if (country) runAfterChange(country.df, () => this.country_changed());
			}

			// Reads the country's list into the box. A state already set shows by its name once the list is here.
			load_states() {
				const country = this.country();
				this.loaded_for = country;
				this.loaded = false;
				this.set_data([]);
				if (!country) return Promise.resolve();

				return hub_erp.data
					.read("Common Code", METHOD, { country }, { type: "GET", silent: true, staleTime: KEEP_MS })
					.then((states) => {
						if (this.loaded_for !== country) return;

						this.loaded = Boolean(states?.length);
						this.set_data(states || []);
						this.set_formatted_input(this.value);
					})
					.catch(() => {});
			}

			// A change of country: the list is read again, and a state that a non-empty new list lacks is cleared.
			country_changed() {
				return this.load_states().then(() => {
					if (this.value && this.loaded && !this.item_of(this.value)) return this.set_value("");
				});
			}

			ask_for_country() {
				if (this.country()) return;

				frappe.show_alert({ message: __("Choose the country first."), indicator: "orange" });
				this.input.blur();
				this.layout?.fields_dict?.[this.country_name]?.set_focus?.();
			}

			// The list's row for a typed code or name, in any case.
			item_of(text) {
				const wanted = String(text || "").trim().toLowerCase();
				const items = this._data || [];

				return (
					items.find((item) => item.value.toLowerCase() === wanted) ||
					items.find((item) => item.label.toLowerCase() === wanted)
				);
			}

			get_input_value() {
				const typed = this.$input?.val();
				const item = this.item_of(typed);

				return item ? item.value : typed;
			}

			// A state that is not a row of the country's list is not kept. Until the list is here, or when it is empty (a country text that
			// names no Country, or a country with no subdivisions), the server's check on save decides.
			validate(value) {
				if (!value) return "";
				if (!this.country()) return "";
				if (!this.loaded) return value;

				const item = this.item_of(value);
				if (item) return item.value;

				frappe.show_alert({ message: __("{0} is not a state or province of {1}.", [value, this.country()]), indicator: "orange" });
				return "";
			}
		};
	}

	// Turns the box `fieldname` of `layout` (a form's or a table row form's layout, or a dialog) into the drop-down of the states of
	// `country`. A box that is already one, a layout without the box, or a framework without the Autocomplete control is left as it is.
	function use(layout, fieldname, country) {
		const control = layout?.fields_dict?.[fieldname];
		if (!control || !country || !frappe.ui.form.ControlAutocomplete) return control;

		frappe.ui.form.ControlHubState ||= defineControl();
		if (control instanceof frappe.ui.form.ControlHubState) return control;

		layout.replace_field(fieldname, { ...control.df, fieldtype: TYPE, [COUNTRY_KEY]: country }, true);
		return layout.fields_dict[fieldname];
	}

	hub_erp.state_box.use = use;
})();
