// License: MIT
// What the coverage of a unit says, shown on the Issue and Warranty Claim forms (hooks.py `doctype_js`). The
// sentence comes from the server (`hub_erp.service.claims.coverage_of`), the one rule every screen asks.
frappe.provide("hub_erp.service");

// Asks for the coverage of the form's Serial No on `date` and shows it in the form's intro. Returns the answer, or
// nothing when the form has no Serial No.
hub_erp.service.show_coverage = function (frm, date) {
	frm.set_intro("");
	if (!frm.doc.serial_no) return Promise.resolve();
	const serial_no = frm.doc.serial_no;
	return frappe.xcall("hub_erp.service.claims.coverage_of", { serial_no, on_date: date }).then((answer) => {
		// A slow answer for a Serial No that has since been changed is dropped.
		if (frm.doc.serial_no !== serial_no) return;
		frm.set_intro(answer.line, answer.parts_covered || answer.labor_covered ? "green" : "orange");
		return answer;
	});
};
