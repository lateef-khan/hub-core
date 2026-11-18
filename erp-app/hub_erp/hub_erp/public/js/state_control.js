// License: MIT
// One State / Province drop-down for every state box in a Desk form or dialog (docs/state-province.md). A Data field named `state`
// (or `billing_state`, `shipping_state`) next to a Country field of the same prefix (`country`, `billing_country`, `country_address`) is shown as
// Frappe's own Autocomplete control, with the states and provinces of the form's country: the box shows the name (Texas) and the
// field keeps the code (TX). The field type stays Data, so no stored value, import or report changes. Loaded by `app_include_js`
// (hooks.py), not on the website, where Frappe has no Autocomplete control. It patches Frappe at run time and changes no Frappe file, as phone_control.js does.
//
// - No country yet: the box asks for the country first and the country box takes the focus.
// - The country changes: the list is read again, and a state that is not in the new country's list is cleared.
// - What is typed must be a row of the list (by name or by code); anything else is cleared when the person leaves the box.
//
// The list comes from `hub_erp.state_list.api.states` (state_list/api.py). The server checks the state again on every save
// (state_list/validate.py), so a feed or an import cannot save one that is not on the list.
//
// A Warehouse has a state and no country, so its box uses the country of System Settings. A table row's state box goes with the
// country of the same row. A box outside a form or a dialog (a list's filter row, a report's filter) is left alone: a filter is text to match.
//
// This leans on `frappe.ui.form.make_control` choosing the control by the field type, on a form's and a dialog's controls knowing
// their `frm` or their `layout` (Frappe 16, public/js/frappe/form/controls/control.js), and on ControlAutocomplete's own methods
// `set_data`, `format_for_input`, `get_input_value` and `validate`. When Frappe is upgraded, open an Address, pick a country and
// check the State box lists its states by name.
(() => {
	const METHOD = "hub_erp.state_list.api.states";
	const STATE_FIELD = /^(?:(.+)_)?state$/;
	const COUNTRY_SUFFIXES = ["country", "country_address"];
	const SITE_COUNTRY_DOCTYPES = new Set(["Warehouse"]);
	// A country's list changes with a Hub Core release, not while a form is open.
	const KEEP_MS = 10 * 60 * 1000;
	const MAX_ITEMS = 500;

	// Returns the name of the Country field a state box goes with, "" for the site's own country, or null when this is not a state box.
	// `state` goes with `country`, `billing_state` with `billing_country`; ERPNext's Quick Entry of a Customer, a Supplier and a
	// Contact asks for its address with `state` and `country_address`, as `country` is the Customer's own.
	function countryFieldOf(opts) {
		const { df, frm, layout } = opts;
		const match = df?.fieldtype === "Data" && !df.options ? STATE_FIELD.exec(df.fieldname || "") : null;
		if (!match || (!frm && !layout?.fields)) return null;

		const prefix = match[1] ? `${match[1]}_` : "";
		const doctype = frm && documentOf(opts).doctype;
		const has = (name) =>
			frm ? Boolean(frappe.meta.get_docfield(doctype, name)) : layout.fields.some((field) => field.fieldname === name);
		const found = COUNTRY_SUFFIXES.map((suffix) => prefix + suffix).find(has);
		if (found) return found;

		return frm && SITE_COUNTRY_DOCTYPES.has(doctype) ? "" : null;
	}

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

	const make_control = frappe.ui.form.make_control;
	let StateControl = null;
	// Every state box on screen, for the form's country-change events. A box whose form was closed leaves the set when it is next looked at.
	const live = new Set();
	const watched = new Set();

	frappe.ui.form.make_control = (opts) => {
		const ready = frappe.ui.form.ControlAutocomplete && countryFieldOf(opts) !== null;
		if (!ready) return make_control(opts);

		StateControl ||= defineControl();
		return new StateControl(opts);
	};

	// The country of a form changed (by a person, an import in the form, a picked address): tell each state box of that document.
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
		return class ControlState extends frappe.ui.form.ControlAutocomplete {
			make_input() {
				this.country_name = countryFieldOf(this);
				this.loaded = false;
				super.make_input();

				// Frappe's own handler opens the list on focus. This one runs first when there is no country to list.
				this.$input.on("focus", () => this.ask_for_country());
				live.add(this);
				this.watch_country();
				this.load_states();
			}

			// Frappe keeps a form's controls when it opens another record of the same DocType, and refreshes them.
			refresh_input() {
				const answer = super.refresh_input();
				if (this.country() !== this.loaded_for) this.load_states();

				return answer;
			}

			get_awesomplete_settings() {
				return { ...super.get_awesomplete_settings(), maxItems: MAX_ITEMS };
			}

			// The country box's value: the form's, the dialog's, or the site's for a Warehouse.
			country() {
				if (this.country_name === "") return frappe.boot?.sysdefaults?.country || "";
				if (this.frm) return documentOf(this).doc?.[this.country_name] || "";

				return this.layout?.fields_dict?.[this.country_name]?.get_value?.() || "";
			}

			watch_country() {
				if (this.frm) return watchFormCountry(documentOf(this).doctype, this.country_name);

				// A dialog's controls are all made before this runs; Frappe calls a field's `onchange` (or `change`) after its value is set.
				setTimeout(() => {
					const country = this.layout?.fields_dict?.[this.country_name];
					if (!country) return;

					runAfterChange(country.df, () => {
						if (live.has(this)) this.country_changed();
					});
				}, 0);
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

						this.loaded = true;
						this.set_data(states || []);
						this.set_formatted_input(this.value);
					})
					.catch(() => {});
			}

			// A change of country: the list is read again, and a state the new list lacks is cleared.
			country_changed() {
				return this.load_states().then(() => {
					if (this.value && this.loaded && !this.item_of(this.value)) return this.set_value("");
				});
			}

			ask_for_country() {
				if (this.country()) return;

				frappe.show_alert({ message: __("Choose the country first."), indicator: "orange" });
				this.input.blur();
				const country = this.layout?.fields_dict?.[this.country_name];
				country?.set_focus?.();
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

			// A state that is not a row of the country's list is not kept. Until the list is here, the server's check on save decides.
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
})();
