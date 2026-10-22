// License: MIT
// The Issue form (hooks.py `doctype_js`): what the coverage of its unit says, the "Customer at a glance" strip
// (customer_glance.js), a Serial No picker that offers only the customer's units, "Open chat" for the conversation the
// case came from, and "Warranty Claim" under Create, like ERPNext's own "Task" button.
frappe.provide("hub_erp.service");

// The link of the conversation, or nothing when it is not a web address: the button must never run a script.
hub_erp.service.chat_url = function (url) {
	return /^https?:\/\//i.test((url || "").trim()) ? url.trim() : null;
};

frappe.ui.form.on("Issue", {
	setup(frm) {
		// A unit belongs to a customer once it is delivered (`Serial No.customer`). With no customer yet, every unit is offered.
		frm.set_query("serial_no", () => ({ filters: frm.doc.customer ? { customer: frm.doc.customer } : {} }));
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
	},
});
