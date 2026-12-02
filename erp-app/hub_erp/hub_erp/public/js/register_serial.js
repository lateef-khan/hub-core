// License: MIT
// The Register dialog (hooks.py `doctype_js`): a customer's serial and its coverage in one step, for a unit the company
// never delivered. The Serial No and the Warranty Coverage are made by `hub_erp.service.registration.register_serial`. Between
// Item and Use, the unit area holds what is known of the serial as soon as it is typed (`show_unit`); under the form, the
// coverage view (service_coverage.js) says what the coverage will be, from the Item's warranty terms and the day bought. When the Item's
// terms name two uses or more (such as home and business use), the dialog asks "Use" (`registration.uses_of`), and the
// coverage view waits for it. A company's own Serial No field that is Mandatory or "Allow in Quick Entry" is in the dialog too
// (`registration.extra_fields`).
frappe.provide("hub_erp.service");

const REGISTRATION = "hub_erp.service.registration";

// The arguments of `register_serial` from the dialog's values: the company's own fields travel together as `extra`.
hub_erp.service.register_args = function (values, extra) {
	return {
		customer: values.customer,
		serial_no: values.serial_no,
		item_code: values.item_code,
		bought_on: values.bought_on,
		proof_of_purchase: values.proof_of_purchase,
		...(values.use ? { use: values.use } : {}),
		extra: Object.fromEntries(extra.map((field) => [field.fieldname, values[field.fieldname]])),
	};
};

// Draws the unit area of the dialog: `notes` are the facts and warnings of the serial (`unit_facts_html`). They do not
// depend on the Use, so they show before it is picked.
hub_erp.service.show_unit = function (dialog, notes) {
	dialog.fields_dict.unit.$wrapper.html(hub_erp.service.unit_facts_html(notes));
};

// The Use field for an Item whose terms name `uses`: asked only when there are two or more, and keeping `current` only when
// it is one of them.
hub_erp.service.use_for_item = function (uses, current) {
	const asks = uses.length > 1;
	return { asks, next: asks && uses.includes(current) ? current : "" };
};

// A company's field, as the dialog draws it.
hub_erp.service.extra_dialog_field = function (field) {
	return { fieldname: field.fieldname, label: field.label, fieldtype: field.fieldtype, options: field.options, reqd: field.reqd };
};

// The Item field after the serial changed. `current` is the field's value, `filled` the Item the dialog itself put there (or
// null), `found` the Item of the new serial (or null when the serial is new). A serial that exists gives its Item; a new serial
// keeps the Item the person picked, but not one the dialog filled for the serial before it.
hub_erp.service.item_for_serial = function (current, filled, found) {
	if (found) return { next: found, filled: current !== found || current === filled ? found : null };
	return { next: current && current === filled ? "" : current || "", filled: null };
};

// Opens the dialog for `customer` (it can be changed), with `serial_no` typed when the caller has it. `onDone(registered, customer)` runs after it saved, with the answer of the
// call (`serial_no`, `coverage`, `line`) and the customer the serial was registered to.
hub_erp.service.register_serial = function ({ customer, serial_no, onDone }) {
	hub_erp.data.read("Serial No", `${REGISTRATION}.extra_fields`).then((extra) => {
		let token = 0;
		const preview = () => {
			const values = dialog.get_values(true) || {};
			const line = dialog.fields_dict.coverage.$wrapper;
			const mine = ++token;
			const clear = () => {
				hub_erp.service.drop_coverage_list(dialog);
				line.empty();
			};
			if (!values.item_code || !values.bought_on) return clear();
			if (uses.length > 1 && !values.use) return clear();
			hub_erp.data
				.read("Warranty Coverage", `${REGISTRATION}.preview`, {
					item_code: values.item_code,
					bought_on: values.bought_on,
					serial_no: values.serial_no,
					...(values.use ? { use: values.use } : {}),
				})
				.then((answer) => {
					if (mine !== token) return;
					line.html(hub_erp.service.coverage_view_html(answer.view));
					hub_erp.service.mount_coverage_list(dialog, line.get(0), answer.view);
				});
		};
		// The unit area: who sold the serial and when it shipped, drawn as soon as the serial is typed, and the warning when
		// "Bought on" is before that. A late answer for a serial that has since been changed is dropped.
		let unit_token = 0;
		const load_unit = () => {
			const serial_no = (dialog.get_value("serial_no") || "").trim();
			const mine = ++unit_token;
			if (!serial_no) return hub_erp.service.show_unit(dialog, {});
			hub_erp.data
				.read("Serial No", `${REGISTRATION}.unit_notes`, { serial_no, bought_on: dialog.get_value("bought_on") })
				.then((notes) => {
					if (mine === unit_token) hub_erp.service.show_unit(dialog, notes);
				});
		};
		let uses = [];
		// The uses of the Item picked: the Use field shows when there are two or more. Clearing a Use that no longer fits
		// runs the field's own change, which draws the line.
		const load_uses = () => {
			const item_code = dialog.get_value("item_code") || "";
			const loaded = item_code ? hub_erp.data.read("Item", `${REGISTRATION}.uses_of`, { item_code }) : Promise.resolve([]);
			loaded.then((found) => {
				if ((dialog.get_value("item_code") || "") !== item_code) return;
				uses = found || [];
				const current = dialog.get_value("use") || "";
				const use = hub_erp.service.use_for_item(uses, current);
				dialog.set_df_property("use", "hidden", use.asks ? 0 : 1);
				dialog.set_df_property("use", "reqd", use.asks ? 1 : 0);
				if (current !== use.next) return dialog.set_value("use", use.next);
				preview();
			});
		};
		let filled = null;
		const fill_item = () => {
			load_unit();
			const serial_no = (dialog.get_value("serial_no") || "").trim();
			const found = serial_no ? hub_erp.data.read("Serial No", `${REGISTRATION}.item_of_serial`, { serial_no }) : Promise.resolve(null);
			found.then((item_code) => {
				if ((dialog.get_value("serial_no") || "").trim() !== serial_no) return;
				const current = dialog.get_value("item_code") || "";
				const item = hub_erp.service.item_for_serial(current, filled, item_code);
				filled = item.filled;
				// Setting the value runs the Item field's own change, which draws the line.
				if (current !== item.next) return dialog.set_value("item_code", item.next);
				preview();
			});
		};
		// An Item the person picks is theirs, even when it is the one the dialog filled before.
		const pick_item = () => {
			if (dialog.get_value("item_code") !== filled) filled = null;
			load_uses();
		};
		const dialog = new frappe.ui.Dialog({
			title: __("Register a serial"),
			fields: [
				{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer", reqd: 1, default: customer },
				{ fieldname: "serial_no", label: __("Serial No"), fieldtype: "Data", reqd: 1, default: serial_no, change: fill_item },
				{
					fieldname: "item_code",
					label: __("Item"),
					fieldtype: "Link",
					options: "Item",
					reqd: 1,
					get_query: () => ({ query: `${REGISTRATION}.registrable_items` }),
					change: pick_item,
				},
				{ fieldtype: "HTML", fieldname: "unit" },
				{
					fieldname: "use",
					label: __("Use"),
					fieldtype: "Link",
					options: "Warranty Use",
					hidden: 1,
					get_query: () => ({ filters: { name: ["in", uses] } }),
					change: preview,
				},
				{ fieldtype: "Column Break" },
				{
					fieldname: "bought_on",
					label: __("Bought on"),
					fieldtype: "Date",
					reqd: 1,
					default: frappe.datetime.get_today(),
					change: () => {
						load_unit();
						preview();
					},
				},
				// The framework's uploader makes a file private unless the document's DocType says otherwise; a receipt holds a name and an address.
				{ fieldname: "proof_of_purchase", label: __("Proof of purchase"), fieldtype: "Attach" },
				...extra.map(hub_erp.service.extra_dialog_field),
				{ fieldtype: "Section Break" },
				{ fieldtype: "HTML", fieldname: "coverage" },
			],
			primary_action_label: __("Register"),
			primary_action(values) {
				hub_erp.data
					.act(`${REGISTRATION}.register_serial`, hub_erp.service.register_args(values, extra), {
						clears: ["Serial No", "Warranty Coverage", "Customer"],
					})
					.then((registered) => {
						dialog.hide();
						frappe.show_alert({ message: __("{0} is registered to {1}.", [registered.serial_no, values.customer]), indicator: "green" });
						if (onDone) onDone(registered, values.customer);
					});
			},
		});
		dialog.show();
	});
};
