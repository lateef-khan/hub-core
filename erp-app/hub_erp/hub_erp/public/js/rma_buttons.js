// License: MIT
// "RMA" under Create on an Issue, a submitted Delivery Note or Sales Invoice, and a Serial No (hooks.py `doctype_js`).
// The server opens an RMA with a line for each unit; it is not saved until the person saves it.
frappe.provide("hub_erp.service");

hub_erp.service.add_make_rma_button = function (frm) {
	frm.add_custom_button(
		__("RMA"),
		() =>
			// A draft the user saves in its form: nothing is changed yet, so nothing is cleared.
			hub_erp.data.call("hub_erp.service.rma.actions.make_rma", { source_doctype: frm.doctype, source_name: frm.doc.name }).then((doc) => {
				frappe.model.sync(doc);
				frappe.set_route("Form", doc.doctype, doc.name);
			}),
		__("Create")
	);
};

// One script serves the four forms, so it is registered once.
if (!hub_erp.service.rma_buttons_registered) {
	hub_erp.service.rma_buttons_registered = true;
	for (const doctype of ["Delivery Note", "Sales Invoice"]) {
		frappe.ui.form.on(doctype, {
			refresh(frm) {
				if (frm.doc.docstatus === 1 && !frm.doc.is_return) hub_erp.service.add_make_rma_button(frm);
			},
		});
	}
	frappe.ui.form.on("Serial No", {
		refresh(frm) {
			if (!frm.is_new()) hub_erp.service.add_make_rma_button(frm);
		},
	});
	frappe.ui.form.on("Issue", {
		refresh(frm) {
			if (!frm.is_new() && frm.doc.status !== "Closed") hub_erp.service.add_make_rma_button(frm);
		},
	});
}
