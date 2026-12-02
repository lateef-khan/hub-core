// License: MIT
// The serial picker of a case (the Issue form, hooks.py `doctype_js`): "Pick a serial" opens a search box that finds any serial
// by the start of its number (the framework's link search of Serial No, which Hub Core's search router gives the Serial No search rule, so a person
// sees what their rights allow, each with its model and customer), and, next to it, the customer's registered serials with what each
// one's coverage says (the pills of coverage_pill.js). "Pick" puts one on the case. "Register a serial" opens the Register dialog
// (register_serial.js) and shows when the serial typed in the search box is not known yet (a brand-new unit). A row the search found
// has its own "Register" when a customer can take it over (`hub_erp.service.registration.can_take_over_many`: out of stock, with no
// owner or a dealer as owner). The customer's list is `hub_erp.service.customer_summary.get`.
frappe.provide("hub_erp.service");

// The rows of the list as HTML. `current` is the serial on the case: it says so and has no Pick button.
hub_erp.service.serial_rows = function (units, current) {
	if (!units.length) return `<div class="text-muted">${__("No registered serials.")}</div>`;
	const service = hub_erp.service;
	return units
		.map((unit) => {
			const pills = unit.components?.length
				? unit.components.map((row) => service.coverage_pill(row)).join(" ")
				: `<span class="indicator-pill gray">${__("Not covered")}</span>`;
			const product = frappe.utils.escape_html(unit.item_name || unit.item_code || "");
			const serial = frappe.utils.escape_html(unit.serial_no);
			const action =
				unit.serial_no === current
					? `<span class="indicator-pill blue">${__("This case")}</span>`
					: `<button class="btn btn-xs btn-default" data-serial="${serial}">${__("Pick")}</button>`;
			return (
				`<div style="display:flex;align-items:center;gap:var(--margin-md);padding:var(--padding-sm) 0;border-bottom:1px solid var(--border-color)">` +
				`<div style="flex:1"><div><b>${serial}</b> <span class="text-muted">${product}</span></div><div>${pills}</div></div>${action}</div>`
			);
		})
		.join("");
};

// What the search found for the serial typed, as HTML. `found` are the framework's link search rows (`value`, and `description` with the
// Serial No's search fields: model and customer). `current` is the serial on the case: it says so and has no Pick button.
// `takeable` holds the serials a customer can take over: each has a Register button too.
hub_erp.service.found_serial_rows = function (found, current, takeable = []) {
	return found
		.map((row) => {
			const serial = frappe.utils.escape_html(row.value);
			const detail = frappe.utils.escape_html(row.description || "");
			const action =
				row.value === current
					? `<span class="indicator-pill blue">${__("This case")}</span>`
					: `<button class="btn btn-xs btn-default" data-serial="${serial}">${__("Pick")}</button>`;
			const register = takeable.includes(row.value)
				? `<button class="btn btn-xs btn-default" data-serial="${serial}" data-register="1">${__("Register")}</button>`
				: "";
			return (
				`<div style="display:flex;align-items:center;gap:var(--margin-md);padding:var(--padding-sm) 0;border-bottom:1px solid var(--border-color)">` +
				`<div style="flex:1"><b>${serial}</b> <span class="text-muted">${detail}</span></div>${register}${action}</div>`
			);
		})
		.join("");
};

// True when the serial typed is in none of the rows found: only then is it a brand-new unit to register. The search lists the serial
// that is exactly what was typed first, so the top rows hold it when it exists. A serial's name has no regard to case, so "t85-1" is
// the serial "T85-1".
hub_erp.service.is_new_serial = function (typed, found) {
	const wanted = (typed || "").trim().toLowerCase();
	return !!wanted && !found.some((row) => row.value.toLowerCase() === wanted);
};

// Opens the picker for the case on `frm`. The customer can be changed in it; a serial picked puts both on the form. A serial found
// by the search belongs to its own customer, which the case takes when it has none (the form's own handler).
hub_erp.service.pick_serial = function (frm) {
	let token = 0;
	const load = () => {
		const customer = dialog.get_value("customer");
		const list = dialog.fields_dict.list.$wrapper;
		if (!customer) return list.html(`<div class="text-muted">${__("Pick a customer first.")}</div>`);
		const mine = ++token;
		hub_erp.data.read("Customer", "hub_erp.service.customer_summary.get", { customer }).then((summary) => {
			if (mine === token) list.html(hub_erp.service.serial_rows(summary.units, frm.doc.serial_no));
		});
	};

	// The serials the search found for `typed`, or none for an empty box.
	const shown = hub_erp.search.newest();
	const show = (found, typed) => {
		const ticket = shown.next();
		const results = dialog.fields_dict.results.$wrapper;
		const offer_register = (offered) => dialog.get_primary_btn().toggle(offered);
		if (!found) {
			results.empty();
			return offer_register(false);
		}

		const fresh = hub_erp.service.is_new_serial(typed, found);
		const draw = (takeable) =>
			results.html(
				hub_erp.service.found_serial_rows(found, frm.doc.serial_no, takeable) +
					(fresh ? `<div class="text-muted">${__("{0} is not a known serial yet.", [frappe.utils.escape_html(typed)])}</div>` : "")
			);
		draw([]);
		offer_register(fresh);
		if (!found.length) return;

		// One question for every row found. Only the newest search may show the answer.
		const serial_nos = found.map((row) => row.value);
		return hub_erp.data.read("Serial No", "hub_erp.service.registration.can_take_over_many", { serial_nos }).then((takeable) => {
			if (shown.is_newest(ticket)) draw(takeable || []);
		});
	};
	const register = (serial_no) =>
		hub_erp.service.register_serial({
			customer: dialog.get_value("customer"),
			serial_no,
			onDone: (registered, customer) => choose(registered.serial_no, customer),
		});
	const pick = (serial_no) => {
		dialog.hide();

		return frm.set_value("serial_no", serial_no);
	};
	const choose = (serial_no, customer = dialog.get_value("customer")) => {
		dialog.hide();
		const set_customer = frm.doc.customer === customer ? Promise.resolve() : frm.set_value("customer", customer);
		return set_customer.then(() => frm.set_value("serial_no", serial_no));
	};
	const dialog = new frappe.ui.Dialog({
		title: __("Pick a serial"),
		fields: [
			{
				fieldname: "search",
				label: __("Find a serial"),
				fieldtype: "Data",
			},
			{ fieldtype: "HTML", fieldname: "results" },
			{ fieldtype: "Section Break" },
			{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer", reqd: 1, default: frm.doc.customer, change: load },
			{ fieldtype: "HTML", fieldname: "list" },
		],
		primary_action_label: __("Register a serial"),
		primary_action() {
			register((dialog.get_value("search") || "").trim());
		},
	});
	dialog.fields_dict.list.$wrapper.on("click", "[data-serial]", (event) => choose(event.currentTarget.dataset.serial));
	dialog.fields_dict.results.$wrapper.on("click", "[data-serial]", (event) => {
		const { serial, register: wants_register } = event.currentTarget.dataset;
		return wants_register ? register(serial) : pick(serial);
	});

	dialog.show();
	// Register a serial waits for the answer to the serial typed now.
	dialog.fields_dict.search.$input.on("input", () => dialog.get_primary_btn().hide());
	hub_erp.search.box({
		input: dialog.fields_dict.search.$input,
		ask: (typed) => hub_erp.data.read("Serial No", "frappe.desk.search.search_link", { doctype: "Serial No", txt: typed, page_length: 10 }),
		show,
		min_chars: hub_erp.search.min_chars("Serial No"),
	});
	dialog.get_primary_btn().hide();
	load();
};
