// License: MIT
// Address suggestions under every Address Line 1 box, in the Desk and the shop (docs/maps.md, "Address suggestions"). Loaded by
// `app_include_js` and `web_include_js` (hooks.py). This file is the one place that decides which boxes get the list and the one
// place that fills a picked address into the fields of the same screen; the list itself is the frappe-ui part
// frontend/src/pages/address_suggestions/, loaded the first time a person types in such a box.
//
// - Every Frappe text box: Frappe draws a form's fields, a quick entry, a dialog (Frappe's own and Webshop's New Address pop-up
//   on /cart) with its Data control, so a field named `address_line1` or `address_line_1` of the type Data gets the list, and a
//   new screen gets it with no code. A box outside a form or dialog (a list's filter) is left alone. This leans on
//   `frappe.ui.form.ControlData.prototype.make_input` (Frappe 16, public/js/frappe/form/controls/data.js), the method that
//   makes the box, and on a control knowing its form (`frm`), its table row (`grid_row`) or its dialog (`layout`). When Frappe
//   is upgraded, type in an Address form's Address Line 1 and check the list still opens.
// - Any other box: `hub_erp.address_autocomplete.attach(input, screen)`, as the shop's guest card does (guest_checkout.js).
//   `screen` is `{ has(fieldname), set(fieldname, value) }` with the Address field names.
//
// The page asks Hub Core only (geolocation/autocomplete/api.py), which asks the address services; their keys stay on the
// server. When autocompletion is off, the first answer says so and the page stops asking.
(() => {
	const LINE_1 = ["address_line1", "address_line_1"];
	// The one name list: each field a picked address gives (Address's names), and the names the same field has on other screens.
	const FIELDS = {
		address_line1: LINE_1,
		city: ["city"],
		county: ["county"],
		state: ["state"],
		pincode: ["pincode", "zip", "zip_code", "pin", "postal_code"],
		country: ["country"],
	};
	const API = "hub_erp.geolocation.autocomplete.api.";
	const PART = "/assets/hub_erp/frontend/address_suggestions/address_suggestions";
	const MIN_LETTERS = 3;

	frappe.provide("hub_erp.address_autocomplete");

	let stopped = false;
	let loading = null;

	// A GET with no Desk dialog on a failure (a rate limit, no network): the box then stays a plain text box.
	function call(method, args) {
		const query = new URLSearchParams(args).toString();
		return fetch(`/api/method/${API}${method}?${query}`, {
			headers: { Accept: "application/json", "X-Frappe-CSRF-Token": frappe.csrf_token || "" },
			credentials: "same-origin",
		}).then((response) => {
			if (!response.ok) throw new Error(`HTTP ${response.status}`);
			return response.json().then((body) => body.message);
		});
	}

	// The list's script and style, once for the page, of the build the server named.
	function load(version) {
		loading ||= Promise.all([
			add("link", { rel: "stylesheet", href: `${PART}.css?v=${version}` }),
			add("script", { src: `${PART}.js?v=${version}` }),
		]).catch((error) => {
			loading = null;
			throw error;
		});
		return loading;
	}

	function add(tag, attributes) {
		return new Promise((resolve, reject) => {
			const element = Object.assign(document.createElement(tag), attributes, { onload: resolve, onerror: reject });
			document.head.appendChild(element);
		});
	}

	// Puts each value of `fields` in the screen's field of that name, or of one of its other names.
	function fill(screen, fields) {
		for (const [field, names] of Object.entries(FIELDS)) {
			const value = fields[field];
			const name = value && names.find((candidate) => screen.has(candidate));
			if (name) screen.set(name, value);
		}
	}

	function attach(input, screen) {
		if (!input || input.dataset.hubAddress) return;
		input.dataset.hubAddress = "1";

		const first = (event) => {
			const text = input.value.trim();
			// The browser's own autofill sets the value with no `inputType`: it is not typing.
			if (stopped || !event.inputType || text.length < MIN_LETTERS) return;

			input.removeEventListener("input", first);
			call("suggest", { text })
				.then((answer) => {
					if (!answer || answer.enabled === false) {
						stopped = true;
						return;
					}

					return load(answer.assets).then(() => mount(input, screen, { text, answer }));
				})
				.catch(() => {});
		};
		input.addEventListener("input", first);
	}

	function mount(input, screen, firstAnswer) {
		const host = document.createElement("div");
		const parent = input.parentElement;
		if (getComputedStyle(parent).position === "static") parent.style.position = "relative";
		input.after(host);

		hub_erp.address_suggestions.mount(
			host,
			{ input, first: firstAnswer },
			{
				suggest: (text) => call("suggest", { text }),
				pick: (id) => call("pick", { id, text: input.value.trim() }),
				fill: (fields) => fill(screen, fields),
				stop: () => {
					stopped = true;
				},
			}
		);
	}

	// The fields of the screen a Frappe control is on: its form, its row of a form's table, or its dialog.
	function controlScreen(control) {
		if (control.grid_row && control.doc) {
			const { doctype, name } = control.doc;
			return {
				has: (fieldname) => Boolean(frappe.meta.get_docfield(doctype, fieldname, name)),
				set: (fieldname, value) => frappe.model.set_value(doctype, name, fieldname, value),
			};
		}

		if (control.frm) {
			return {
				has: (fieldname) => Boolean(control.frm.fields_dict[fieldname]),
				set: (fieldname, value) => control.frm.set_value(fieldname, value),
			};
		}

		const layout = control.layout;
		if (layout && layout.fields_dict) {
			return {
				has: (fieldname) => Boolean(layout.fields_dict[fieldname]),
				set: (fieldname, value) => layout.set_value(fieldname, value),
			};
		}

		return null;
	}

	// On the Desk, Frappe's boot says whether autocompletion is on; a website page has no such boot, and the first answer says.
	function turnedOff() {
		const boot = frappe.boot || {};
		return "enable_address_autocompletion" in boot && !boot.enable_address_autocompletion;
	}

	function patchDataControl() {
		const ControlData = frappe.ui && frappe.ui.form && frappe.ui.form.ControlData;
		if (!ControlData || ControlData.prototype.make_input.hubAddress) return;

		const make_input = ControlData.prototype.make_input;
		const patched = function (...args) {
			const result = make_input.apply(this, args);
			const df = this.df || {};
			if (df.fieldtype === "Data" && LINE_1.includes(df.fieldname) && this.input && !turnedOff()) {
				const screen = controlScreen(this);
				if (screen) attach(this.input, screen);
			}

			return result;
		};
		patched.hubAddress = true;
		ControlData.prototype.make_input = patched;
	}

	hub_erp.address_autocomplete.attach = attach;
	hub_erp.address_autocomplete.fill = fill;
	patchDataControl();
})();
