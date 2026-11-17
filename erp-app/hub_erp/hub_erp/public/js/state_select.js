// License: MIT
// The State / Province drop-down for a plain page (the shop's guest checkout card, guest_checkout.js): a `<select>` that shows the
// names of the country's states and provinces and holds the code (Texas, TX), as state_control.js does in the Desk. The list is read
// again when the country box changes. A native `<select>` is kept on purpose: a phone opens its own picker, and a keyboard
// jumps to a name by typing its first letters.
//
// `hub_erp.state_select.attach($state, $country)` takes the two jQuery boxes and gives `{ set(code) }`: the code a picked address
// gives. A code that is not in the country's list leaves the box empty. Loaded by `web_include_js` (hooks.py), after hub_data.bundle.js.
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

	hub_erp.state_select.attach = attach;
})();
