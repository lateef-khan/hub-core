// License: MIT
// The Sales Order's Partner menu (hooks.py `doctype_js`, shipping/partner_send.py). Each partner send is a draft
// Delivery Note of the order's lines on a Partner point, with its own Partner menu (delivery_note_partner.js). The
// order's menu opens them; the server counts them on load (`partner_notes_count`).
frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1 || !frm.doc.__onload?.hub_erp_partner_notes) return;

		frm.add_custom_button(
			__("Partner sends"),
			() => frappe.set_route("List", "Delivery Note", { against_sales_order: frm.doc.name, fulfillment_point: ["is", "set"] }),
			__("Partner")
		);
	},
});
