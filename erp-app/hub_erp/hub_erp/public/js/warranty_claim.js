// License: MIT
// The Warranty Claim form (hooks.py `doctype_js`): what the coverage of its unit says on the Issue Date. A new claim,
// or one whose Serial No changes, also gets the two Covered checks from that answer, as the server does when it saves
// (`hub_erp.service.claims.fill_coverage`). The checks stay read-only until that save, so the save does not undo a
// person's change; a person can change them after that.
const COVERAGE_CHECKS = ["parts_covered", "labor_covered"];

function lock_coverage_checks(frm) {
	const locked = frm.is_new() || frm.doc.serial_no !== frm.saved_serial_no;
	COVERAGE_CHECKS.forEach((field) => frm.set_df_property(field, "read_only", locked ? 1 : 0));
	return locked;
}

frappe.ui.form.on("Warranty Claim", {
	refresh(frm) {
		if (!frm.is_dirty()) frm.saved_serial_no = frm.doc.serial_no;
		lock_coverage_checks(frm);
		hub_erp.service.show_coverage(frm, frm.doc.complaint_date);
	},

	serial_no(frm) {
		const locked = lock_coverage_checks(frm);
		hub_erp.service.show_coverage(frm, frm.doc.complaint_date).then((answer) => {
			if (!answer || !locked) return;
			frm.set_value("parts_covered", answer.parts_covered);
			frm.set_value("labor_covered", answer.labor_covered);
		});
	},
});
