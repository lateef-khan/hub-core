// License: MIT
// The Supplier form (hooks.py `doctype_js`): the "Contractor" section (area, skills, labor pricing) shows only
// for a Supplier of the contractor group of Support Settings, or of a group under it.
frappe.provide("hub_erp.service");

hub_erp.service.show_contractor_section = function (frm) {
	const group = frm.doc.supplier_group || "";
	frm.toggle_display("contractor_section", false);
	if (!group) return;
	hub_erp.data.read("Supplier Group", "hub_erp.service.contractors.api.is_contractor_group", { group }).then((yes) => {
		if (yes && frm.doc.supplier_group === group) frm.toggle_display("contractor_section", true);
	});
};

frappe.ui.form.on("Supplier", {
	refresh: (frm) => hub_erp.service.show_contractor_section(frm),
	supplier_group: (frm) => hub_erp.service.show_contractor_section(frm),
});
