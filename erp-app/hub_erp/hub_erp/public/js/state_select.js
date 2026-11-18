// License: MIT
// The State / Province drop-down for a plain page (the shop's guest checkout card, guest_checkout.js): a `<select>` that shows the
// names of the country's states and provinces and holds the code (Texas, TX), as state_control.js does in the Desk. The list is read
// again when the country box changes. A native `<select>` is kept on purpose: a phone opens its own picker, and a keyboard
// jumps to a name by typing its first letters.
//
// `hub_erp.state_select.attach($state, $country)` takes the two jQuery boxes and gives `{ set(code) }`: the code a picked address
// gives. A code that is not in the country's list leaves the box empty. Loaded by `web_include_js` (hooks.py), after hub_data.bundle.js.
//
// A website page has no Autocomplete control, so a Frappe state box there (Webshop's New Address pop-up on /cart, the Address web
// form of /addresses) gets the same `<select>` in place of its text box: a Data field named `state` (or `billing_state`) in a
// dialog or web form with a Country field of the same prefix. The text box stays, hidden, and holds the code, so Frappe reads and
// saves the field as before. This leans on `frappe.ui.form.ControlData.prototype.make_input`, `set_input` and `set_value`, a
// control knowing its dialog (`layout`), and the country field's `change` or `onchange` (Frappe 16), as address_autocomplete.js does.
// When Frappe is upgraded, open "New Address" on /cart, pick a country and check the State box lists its states by name.
(() => {
	const METHOD = "hub_erp.state_list.api.states";
	const KEEP_MS = 10 * 60 * 1000;
	const STATE_FIELD = /^(?:(.+)_)?state$/;

	frappe.provide("hub_erp.state_select");

	function attach($state, $country) {
		let wanted = $state.val() || "";
		let loading = Promise.resolve();

		function show(placeholder, states) {
			$state.empty().append($("<option></option>").val("").text(placeholder));
			for (const { value, label } of states) $("<option></option>").val(value).text(label).appendTo($state);

			$state.prop("disabled", !states.length);
			$state.val(states.some((state) => state.value === wanted) ? wanted : "");
		}

		function load() {
			const country = $country.val();
			if (!country) return show(__("Choose the country first"), []);

			show(__("Loading..."), []);
			loading = hub_erp.data
				.read("Common Code", METHOD, { country }, { type: "GET", silent: true, staleTime: KEEP_MS })
				.then((states) => {
					if ($country.val() !== country) return;

					show(states?.length ? __("Choose a state or province") : __("No states or provinces"), states || []);
				})
				.catch(() => {});
			return loading;
		}

		$country.on("change", () => {
			wanted = "";
			load();
		});
		$state.on("change", () => {
			wanted = $state.val() || "";
		});
		load();

		return {
			// The picked address gives the country first, then the state: wait for the country's list.
			set(code) {
				wanted = code || "";

				return loading.then(() => {
					const known = $state.find("option").toArray().some((option) => option.value === wanted);
					$state.val(known ? wanted : "");
				});
			},
		};
	}

	// The country box of a dialog as `attach` reads it: its value, and its `change` (or `onchange`), which Frappe calls after the value is set.
	function countryBox(country, changed) {
		return {
			val: () => country.get_value() || "",
			on(_event, handler) {
				const key = country.df.change ? "change" : "onchange";
				const previous = country.df[key];
				country.df[key] = function (...args) {
					const answer = previous?.apply(this, args);
					handler();
					changed();

					return answer;
				};
			},
		};
	}

	// Puts the `<select>` in place of a Frappe state box. The dialog's controls are all made before this runs.
	function replaceBox(control, country_name) {
		const country = control.layout.fields_dict[country_name];
		if (!country || !control.$input) return;

		const $select = $('<select class="form-control"></select>').insertAfter(control.$input);
		control.$input.hide();

		const stored = () => control.$input.val() || "";
		// A new country keeps a state its list has, and clears one it lacks, as the Desk's box does.
		const keepIfListed = () =>
			picker.set(stored()).then(() => {
				const code = $select.val() || "";
				if (code !== stored()) control.set_value(code);
			});
		const picker = attach($select, countryBox(country, keepIfListed));

		$select.on("change", () => control.set_value($select.val() || ""));
		const set_input = control.set_input;
		control.set_input = function (value, ...args) {
			const answer = set_input.call(this, value, ...args);
			if (($select.val() || "") !== (value || "")) picker.set(value);

			return answer;
		};
		picker.set(stored());
	}

	function patchDataControl() {
		const ControlData = frappe.ui?.form?.ControlData;
		if (!ControlData || ControlData.prototype.make_input.hubState) return;

		const make_input = ControlData.prototype.make_input;
		const patched = function (...args) {
			const result = make_input.apply(this, args);
			const df = this.df || {};
			const match = df.fieldtype === "Data" && !df.options && !this.frm ? STATE_FIELD.exec(df.fieldname || "") : null;
			if (match && this.layout?.fields_dict) {
				const prefix = match[1] ? `${match[1]}_` : "";
				const country_name = `${prefix}country`;
				setTimeout(() => replaceBox(this, country_name), 0);
			}

			return result;
		};
		patched.hubState = true;
		ControlData.prototype.make_input = patched;
	}

	hub_erp.state_select.attach = attach;
	patchDataControl();
	// A web form's page loads its own controls after this script and makes its form in `frappe.ready`; this runs first.
	frappe.ready?.(patchDataControl);
})();
