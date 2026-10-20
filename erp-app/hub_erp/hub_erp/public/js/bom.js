// License: MIT
// The "Compare with previous version" button of a saved BOM (hooks.py `doctype_js`). It opens the Parts Explorer page
// (/app/parts-explorer?bom=...&compare_with=...) with this BOM and the same item's newest submitted BOM that was made
// before it.
frappe.ui.form.on("BOM", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Compare with previous version"), () => compare_with_previous(frm));
	},
});

function compare_with_previous(frm) {
	frappe.xcall("hub_erp.parts_explorer.api.previous_bom", { bom: frm.doc.name }).then((previous) => {
		if (!previous) {
			frappe.msgprint(
				__("{0} is the first version of {1}: there is no earlier BOM to compare it with.", [
					frm.doc.name,
					frm.doc.item,
				])
			);
			return;
		}
		frappe.set_route("parts-explorer", { bom: frm.doc.name, compare_with: previous });
	});
}
