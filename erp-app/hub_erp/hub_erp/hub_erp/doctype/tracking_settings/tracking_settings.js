// License: MIT
// The Service list of the Tracking Services table is the tracking providers the installed apps list in hooks.py
// (hub_erp_tracking_providers), so the server sends the names when the form loads. They are set on `refresh`, not
// `onload`: the framework runs `onload` before it draws the table, and a table not drawn yet takes no change to its
// fields, so the list stayed empty. A row added later, and a row's own form, copy the table's fields.
frappe.ui.form.on("Tracking Settings", {
	refresh(frm) {
		const names = ["", ...(frm.doc.__onload?.provider_names || [])].join("\n");
		frm.fields_dict.tracking_services.grid.update_docfield_property("service", "options", names);
	},
});
