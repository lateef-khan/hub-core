// License: MIT
// The serial picker of a case (the Issue form, hooks.py `doctype_js`): "Pick a serial" opens the customer's registered serials with
// what each one's coverage says (the pills of coverage_pill.js), "Pick" puts one on the case, and "Register a serial" opens the
// Register dialog (register_serial.js) for a unit that is not there yet. The list is the customer's units from
// `hub_erp.service.customer_summary.get`.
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

// Opens the picker for the case on `frm`. The customer can be changed in it; a serial picked puts both on the form.
hub_erp.service.pick_serial = function (frm) {
	let token = 0;
	const load = () => {
		const customer = dialog.get_value("customer");
		const list = dialog.fields_dict.list.$wrapper;
		if (!customer) return list.html(`<div class="text-muted">${__("Pick a customer first.")}</div>`);
		const mine = ++token;
		frappe.xcall("hub_erp.service.customer_summary.get", { customer }).then((summary) => {
			if (mine === token) list.html(hub_erp.service.serial_rows(summary.units, frm.doc.serial_no));
		});
	};
	const choose = (serial_no, customer = dialog.get_value("customer")) => {
		dialog.hide();
		const set_customer = frm.doc.customer === customer ? Promise.resolve() : frm.set_value("customer", customer);
		return set_customer.then(() => frm.set_value("serial_no", serial_no));
	};
	const dialog = new frappe.ui.Dialog({
		title: __("Registered serials"),
		fields: [
			{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer", reqd: 1, default: frm.doc.customer, change: load },
			{ fieldtype: "HTML", fieldname: "list" },
		],
		primary_action_label: __("Register a serial"),
		primary_action() {
			hub_erp.service.register_serial({
				customer: dialog.get_value("customer"),
				onDone: (registered, customer) => choose(registered.serial_no, customer),
			});
		},
	});
	dialog.fields_dict.list.$wrapper.on("click", "[data-serial]", (event) => choose(event.currentTarget.dataset.serial));
	dialog.show();
	load();
};
