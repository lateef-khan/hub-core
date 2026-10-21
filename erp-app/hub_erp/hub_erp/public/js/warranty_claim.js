// License: MIT
// The Warranty Claim form (hooks.py `doctype_js`): what the coverage of its unit says on the Issue Date. A new claim,
// or one whose Serial No changes, also gets the two Covered checks from that answer, as the server does when it saves
// (`hub_erp.service.claims.fill_coverage`). The checks stay read-only until that save, so the save does not undo a
// person's change; a person can change them after that. When the Serial No goes back to the saved one, the checks go
// back to their saved values. A saved claim that is not Closed or Cancelled has Create > "Task", the visit
// (hub_erp.service.visits.make_task).
const COVERAGE_CHECKS = ["parts_covered", "labor_covered"];

function lock_coverage_checks(frm) {
	const locked = frm.is_new() || frm.doc.serial_no !== frm.saved_serial_no;
	COVERAGE_CHECKS.forEach((field) => frm.set_df_property(field, "read_only", locked ? 1 : 0));
	return locked;
}

frappe.ui.form.on("Warranty Claim", {
	setup(frm) {
		// A part's visit is a Task of this claim (hub_erp.service.visits.check_part_visits).
		frm.set_query("task", "parts", () => ({ filters: { warranty_claim: frm.doc.name } }));
	},

	refresh(frm) {
		if (!frm.is_dirty()) {
			frm.saved_serial_no = frm.doc.serial_no;
			frm.saved_checks = COVERAGE_CHECKS.map((field) => frm.doc[field]);
		}
		lock_coverage_checks(frm);
		hub_erp.service.show_coverage(frm, frm.doc.complaint_date);
		if (!frm.is_new() && !["Closed", "Cancelled"].includes(frm.doc.status)) {
			frm.add_custom_button(
				__("Task"),
				() =>
					frappe.model.open_mapped_doc({
						method: "hub_erp.service.visits.make_task",
						frm: frm,
					}),
				__("Create")
			);
		}
	},

	serial_no(frm) {
		const locked = lock_coverage_checks(frm);
		const serial_no = frm.doc.serial_no;
		if (!locked) COVERAGE_CHECKS.forEach((field, i) => frm.set_value(field, frm.saved_checks[i]));
		hub_erp.service.show_coverage(frm, frm.doc.complaint_date).then((answer) => {
			if (!answer || !locked || frm.doc.serial_no !== serial_no) return;
			frm.set_value("parts_covered", answer.parts_covered);
			frm.set_value("labor_covered", answer.labor_covered);
		});
	},
});
