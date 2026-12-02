// License: MIT
// The State / Province drop-down for a plain page (the shop's guest checkout card, guest_checkout.js): a `<select>` that shows the
// names of the country's states and provinces and holds the code (Texas, TX), as state_box.js does in the Desk. The list is read
// again when the country box changes. A native `<select>` is kept on purpose: a phone opens its own picker, and a keyboard
// jumps to a name by typing its first letters.
//
// The one web helper, for every website place that asks for a state:
//
// - `hub_erp.state_select.attach($state, $country)` takes two plain jQuery boxes and gives `{ set(code) }`: the code a picked address
//   gives. A code that is not in the country's list leaves the box empty. The guest card calls it (guest_checkout.js).
// - `hub_erp.state_select.box(state, country)` takes a framework state box and its country box of a website dialog or web form. A website
//   page has no Autocomplete control, so the state box gets the same `<select>` in place of its text box. The text box stays, hidden,
//   and holds the code, so the framework reads and saves the field as before. Webshop's New Address pop-up on /cart (cart_address_state.js)
//   and the Address web form of /address (address_web_form.js) call it.
//
// Loaded by `web_include_js` (hooks.py), after hub_data.bundle.js. `box` leans on a framework version 16 control's `$input`, `set_input` and
// `set_value`, and on the country field's `change` or `onchange`, which the framework calls after its value is set. When the framework is upgraded,
// open "New Address" on /cart, pick a country and check the State box lists its states by name.
(() => {
	const METHOD = "hub_erp.state_list.api.states";
	const KEEP_MS = 10 * 60 * 1000;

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

	// The country box of a dialog as `attach` reads it: its value, and its `change` (or `onchange`), which the framework calls after the value is set.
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

	// Puts the `<select>` in place of a framework state box, which follows the framework country box `country`. A box that has it already is left alone.
	function box(control, country) {
		if (!control?.$input || !country || control.hubStateSelect) return;

		control.hubStateSelect = true;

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

	hub_erp.state_select.attach = attach;
	hub_erp.state_select.box = box;
})();
