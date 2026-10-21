// License: MIT
// The Warranty Claim form (hooks.py `doctype_js`): what the coverage of its unit says on the Issue Date. A new claim,
// or one whose Serial No changes, also gets the two Covered checks from that answer, as the server does when it saves
// (`hub_erp.service.claims.fill_coverage`); a person can change them after that. A new part row starts as Covered
// when the claim's parts are.
frappe.ui.form.on("Warranty Claim", {
	refresh(frm) {
		hub_erp.service.show_coverage(frm, frm.doc.complaint_date);
	},

	serial_no(frm) {
		hub_erp.service.show_coverage(frm, frm.doc.complaint_date).then((answer) => {
			if (!answer) return;
			frm.set_value("parts_covered", answer.parts_covered);
			frm.set_value("labor_covered", answer.labor_covered);
		});
	},

	parts_add(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, "covered", frm.doc.parts_covered ? 1 : 0);
	},
});
