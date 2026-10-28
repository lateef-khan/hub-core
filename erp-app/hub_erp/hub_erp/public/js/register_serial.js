// License: MIT
// The Register dialog (hooks.py `doctype_js`): a customer's serial and its coverage in one step, for a unit the company
// never delivered. The Serial No and the Warranty Coverage are made by `hub_erp.service.registration.register_serial`; the
// line under the form says what the coverage will be, from the Item's periods and the day bought. A company's own Serial No
// field that is Mandatory or "Allow in Quick Entry" is in the dialog too (`registration.extra_fields`).
frappe.provide("hub_erp.service");

const REGISTRATION = "hub_erp.service.registration";

// The arguments of `register_serial` from the dialog's values: the company's own fields travel together as `extra`.
hub_erp.service.register_args = function (values, extra) {
	return {
		customer: values.customer,
		serial_no: values.serial_no,
		item_code: values.item_code,
		bought_on: values.bought_on,
		extra: Object.fromEntries(extra.map((field) => [field.fieldname, values[field.fieldname]])),
	};
};

// A company's field, as the dialog draws it.
hub_erp.service.extra_dialog_field = function (field) {
	return { fieldname: field.fieldname, label: field.label, fieldtype: field.fieldtype, options: field.options, reqd: field.reqd };
};

// Opens the dialog for `customer` (it can be changed). `onDone(registered, customer)` runs after it saved, with the answer of the
// call (`serial_no`, `coverage`, `line`) and the customer the serial was registered to.
hub_erp.service.register_serial = function ({ customer, onDone }) {
	frappe.xcall(`${REGISTRATION}.extra_fields`).then((extra) => {
		let token = 0;
		const preview = () => {
			const values = dialog.get_values(true) || {};
			const line = dialog.fields_dict.coverage.$wrapper;
			if (!values.item_code || !values.bought_on) return line.empty();
			const mine = ++token;
			frappe
				.xcall(`${REGISTRATION}.preview`, {
					item_code: values.item_code,
					bought_on: values.bought_on,
					serial_no: values.serial_no,
				})
				.then((answer) => {
					if (mine !== token) return;
					const covered = answer.parts_covered_until || answer.labor_covered_until;
					line.html($(`<div class="indicator-pill ${covered ? "green" : "gray"}"></div>`).text(answer.line));
				});
		};
		// A serial that exists has its Item already: fill it, so the person does not pick one. A new serial keeps the Item the
		// person picked, but not one the dialog filled for the serial before it.
		let filled = null;
		const fill_item = () => {
			const serial_no = (dialog.get_value("serial_no") || "").trim();
			const found = serial_no ? frappe.xcall(`${REGISTRATION}.item_of_serial`, { serial_no }) : Promise.resolve(null);
			found.then((item_code) => {
				if ((dialog.get_value("serial_no") || "").trim() !== serial_no) return;
				const current = dialog.get_value("item_code");
				const next = item_code || (current && current === filled ? "" : current);
				filled = item_code && (current !== item_code || current === filled) ? item_code : null;
				// Setting the value runs the Item field's own change, which draws the line.
				if ((current || "") !== (next || "")) return dialog.set_value("item_code", next);
				preview();
			});
		};
		const dialog = new frappe.ui.Dialog({
			title: __("Register a serial"),
			fields: [
				{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer", reqd: 1, default: customer },
				{ fieldname: "serial_no", label: __("Serial No"), fieldtype: "Data", reqd: 1, change: fill_item },
				{
					fieldname: "item_code",
					label: __("Model"),
					fieldtype: "Link",
					options: "Item",
					reqd: 1,
					get_query: () => ({ filters: { has_serial_no: 1, disabled: 0 } }),
					change: preview,
				},
				{ fieldtype: "Column Break" },
				{
					fieldname: "bought_on",
					label: __("Bought on"),
					fieldtype: "Date",
					reqd: 1,
					default: frappe.datetime.get_today(),
					change: preview,
				},
				...extra.map(hub_erp.service.extra_dialog_field),
				{ fieldtype: "Section Break" },
				{ fieldtype: "HTML", fieldname: "coverage" },
			],
			primary_action_label: __("Register"),
			primary_action(values) {
				frappe.xcall(`${REGISTRATION}.register_serial`, hub_erp.service.register_args(values, extra)).then((registered) => {
					dialog.hide();
					frappe.show_alert({ message: __("{0} is registered to {1}.", [registered.serial_no, values.customer]), indicator: "green" });
					if (onDone) onDone(registered, values.customer);
				});
			},
		});
		dialog.show();
	});
};
