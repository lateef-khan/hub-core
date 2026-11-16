// License: MIT
// The "Compare with previous version" button of a saved BOM (hooks.py `doctype_js`). It opens the Item Explorer page
// (/app/item-explorer?bom=...&compare_with=...) with this BOM and the same item's newest submitted BOM that was made
// before it. The "Open the drawing" button opens the Exploded View viewer for the drawing whose callouts name this BOM's lines.
frappe.ui.form.on("BOM", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Compare with previous version"), () => compare_with_previous(frm));
		add_drawing_buttons(frm);
	},
});

function add_drawing_buttons(frm) {
	// A form refreshes often and the answer is slow: only the latest refresh adds the buttons.
	const ticket = (frm.__open_drawing = (frm.__open_drawing || 0) + 1);
	hub_erp.data.read("Exploded View", "hub_erp.exploded_view.api.drawings_for_bom", { bom: frm.doc.name }).then((drawings) => {
		if (ticket !== frm.__open_drawing || !drawings.length) return;
		const label = __("Open the drawing");
		if (drawings.length === 1) {
			frm.add_custom_button(label, () => frappe.set_route("exploded-view-viewer", drawings[0].view));
			return;
		}
		for (const drawing of drawings) {
			frm.add_custom_button(drawing.title, () => frappe.set_route("exploded-view-viewer", drawing.view), label);
		}
	});
}

function compare_with_previous(frm) {
	hub_erp.data.read("BOM", "hub_erp.item_explorer.api.previous_bom", { bom: frm.doc.name }).then((previous) => {
		if (!previous) {
			frappe.msgprint(
				__("{0} is the first version of {1}: there is no earlier BOM to compare it with.", [
					frm.doc.name,
					frm.doc.item,
				])
			);
			return;
		}
		frappe.set_route("item-explorer", { bom: frm.doc.name, compare_with: previous });
	});
}
