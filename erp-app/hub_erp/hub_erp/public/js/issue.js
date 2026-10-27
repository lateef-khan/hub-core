// License: MIT
// The Issue form (hooks.py `doctype_js`): what the coverage of its unit says, the "Customer at a glance" strip
// (customer_glance.js), a Serial No picker that offers only the customer's units, the unit's owner as the customer of a
// case made from the unit, "Open chat" for the conversation the case came from, and "Warranty Claim" under Create, like
// ERPNext's own "Task" button.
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
		const chat = hub_erp.service.chat_url(frm.doc.conversation_url);
		if (chat) frm.add_custom_button(__("Open chat"), () => window.open(chat, "_blank", "noopener"));
		if (frm.is_new() || frm.doc.status === "Closed") return;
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
