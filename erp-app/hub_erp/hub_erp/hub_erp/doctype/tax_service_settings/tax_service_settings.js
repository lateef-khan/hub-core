// License: MIT
// The Provider list is the tax providers the installed apps list in hooks.py (hub_erp_tax_providers), so the server
// sends the names when the form loads. A row of the Companies table takes a Tax Account of its own company: a leaf
// account of the Tax type (an ERPNext Account belongs to one company).
frappe.ui.form.on("Tax Service Settings", {
	setup(frm) {
		frm.set_query("tax_account", "companies", (_doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			return { filters: { company: row.company, account_type: "Tax", is_group: 0 } };
		});
	},
	onload(frm) {
		frm.set_df_property("provider", "options", ["", ...(frm.doc.__onload?.provider_names || [])].join("\n"));
	},
});

frappe.ui.form.on("Tax Service Company", {
	company(frm, cdt, cdn) {
		// The Tax Account of another company would be refused on save.
		frappe.model.set_value(cdt, cdn, "tax_account", "");
	},
});
