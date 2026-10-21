// License: MIT
// The "Service History" button of a saved Serial No (hooks.py `doctype_js`): the Service History report for this unit.
frappe.ui.form.on("Serial No", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Service History"), () =>
			frappe.set_route("query-report", "Service History", { serial_no: frm.doc.name })
		);
	},
});
