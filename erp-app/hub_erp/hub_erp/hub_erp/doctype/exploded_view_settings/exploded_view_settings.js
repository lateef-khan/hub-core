// License: MIT
// The callout field is picked from the BOM Item fields that can hold a number as text.
frappe.ui.form.on("Exploded View Settings", {
	refresh(frm) {
		hub_erp.data
			.read("BOM Item", "hub_erp.hub_erp.doctype.exploded_view_settings.exploded_view_settings.get_choices")
			.then((choices) => frm.set_df_property("callout_field", "options", choices));
	},
});
