// License: MIT
// The Provider list is the tax providers the installed apps list in hooks.py (hub_erp_tax_providers), so the server
// sends the names when the form loads. The Tax Account is a leaf account of the Tax type.
frappe.ui.form.on("Tax Service Settings", {
	setup(frm) {
		frm.set_query("tax_account", () => ({ filters: { account_type: "Tax", is_group: 0 } }));
	},
	onload(frm) {
		frm.set_df_property("provider", "options", ["", ...(frm.doc.__onload?.provider_names || [])].join("\n"));
	},
});
