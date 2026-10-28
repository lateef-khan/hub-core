// License: MIT
// The Issue form (hooks.py `doctype_js`): what the coverage of its unit says, the "Customer at a glance" strip
// (customer_glance.js), the Case path bar (case_path.js), a Serial No picker that offers only the customer's units, the unit's
// owner as the customer of a case made from the unit, "Pick a serial" (serial_picker.js: the customer's registered serials, and
// Register a serial), "Send items" (the item picker, which makes the claim and its order in one step), "Open chat" for the
// conversation the case came from, and "Warranty Claim" under Create, like ERPNext's own "Task" button. An open case has the
// next-step buttons "Book visit", which opens the visit of the case's claim (with no claim, the claim is made when the visit is saved), and "Solved remotely"
// (solve_remotely.js) while the case has no claim.
frappe.provide("hub_erp.service");

// The link of the conversation, or nothing when it is not a web address: the button must never run a script.
hub_erp.service.chat_url = function (url) {
	return /^https?:\/\//i.test((url || "").trim()) ? url.trim() : null;
};

// A case made from a unit ("Issue +" on a Serial No) is its owner's (`Serial No.customer`): fill an empty customer. The server
// does the same on save (`claims.fill_customer_from_unit`); this shows it before.
hub_erp.service.fill_customer_from_unit = function (frm) {
	if (!frm.doc.serial_no || frm.doc.customer) return;
	return frappe.db.get_value("Serial No", frm.doc.serial_no, "customer").then((r) => {
		const customer = r && r.message && r.message.customer;
		if (customer && !frm.doc.customer) frm.set_value("customer", customer);
	});
};

// "Send items": the Item Explorer in a dialog, on the model of the case's serial. "Create claim and order" makes the case's
// Warranty Claim with the picked items and a draft Sales Order for them (`hub_erp.service.send_items.send`), and opens the
// order for a person to submit. A new or changed case is saved first: the claim is made from the saved case.
hub_erp.service.send_items = function (frm) {
	const saved = frm.is_dirty() ? frm.save() : Promise.resolve();
	return saved
		.then(() => frappe.require("item_explorer.bundle.js"))
		.then(() =>
			hub_erp.item_explorer.pick({
				title: __("Send items · {0}", [frm.doc.name]),
				serial_no: frm.doc.serial_no,
				customer: frm.doc.customer,
				quote_args: { issue: frm.doc.name },
				primary_label: __("Create claim and order"),
				onDone: (picks, dialog) =>
					frappe
						.xcall("hub_erp.service.send_items.send", {
							issue: frm.doc.name,
							items: picks.map(({ item_code, qty }) => ({ item_code, qty })),
						})
						.then((made) => {
							dialog.hide();
							frappe.show_alert({ message: __("{0} and {1} are made.", [made.claim, made.sales_order]), indicator: "green" });
							frappe.set_route("Form", "Sales Order", made.sales_order);
						}),
			})
		);
};

// "Book visit": the visit of the case's open Warranty Claim, opened for a person to save (task.js then books the contractor).
hub_erp.service.book_visit_of_case = function (frm) {
	const saved = frm.is_dirty() ? frm.save() : Promise.resolve();
	return saved.then(() =>
		frappe.model.open_mapped_doc({ method: "hub_erp.service.visits.make_task_of_issue", frm: frm })
	);
};

frappe.ui.form.on("Issue", {
	setup(frm) {
		// A unit belongs to a customer once it is delivered (`Serial No.customer`). With no customer yet, every unit is offered.
		frm.set_query("serial_no", () => ({ filters: frm.doc.customer ? { customer: frm.doc.customer } : {} }));
	},

	onload(frm) {
		if (frm.is_new()) return hub_erp.service.fill_customer_from_unit(frm);
	},

	refresh(frm) {
		hub_erp.service.show_coverage(frm);
		hub_erp.service.show_glance(frm, frm.doc.customer, { serial_no: frm.doc.serial_no, issue: frm.doc.name });
		const name = frm.doc.name;
		hub_erp.service.show_case_path(frm).then((path) => {
			if (frm.doc.name !== name || frm.is_new() || ["Resolved", "Closed"].includes(frm.doc.status)) return;
			if (!path) frm.add_custom_button(__("Solved remotely"), () => hub_erp.service.solve_remotely(frm));
			frm.add_custom_button(__("Book visit"), () => hub_erp.service.book_visit_of_case(frm));
		});
		const chat = hub_erp.service.chat_url(frm.doc.conversation_url);
		if (chat) frm.add_custom_button(__("Open chat"), () => window.open(chat, "_blank", "noopener"));
		if (frm.doc.status === "Closed") return;
		frm.add_custom_button(frm.doc.serial_no ? __("Change serial") : __("Pick a serial"), () => hub_erp.service.pick_serial(frm));
		if (frm.is_new()) return;
		frm.add_custom_button(__("Send items"), () => hub_erp.service.send_items(frm));
		frm.add_custom_button(
			__("Warranty Claim"),
			() => {
				frappe.model.open_mapped_doc({
					method: "hub_erp.service.claims.make_warranty_claim",
					frm: frm,
				});
			},
			__("Create")
		);
	},

	serial_no(frm) {
		hub_erp.service.show_coverage(frm);
		hub_erp.service.fill_customer_from_unit(frm);
	},
});
