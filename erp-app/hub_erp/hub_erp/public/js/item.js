// License: MIT
// "See it on the drawing" on a saved Item (hooks.py `doctype_js`): when a BOM line of a drawing's machine is this part and
// carries a callout number the drawing has a hotspot for, the button opens the Exploded View viewer flown to that callout.
// With the part on more than one drawing, the button is a list of them.
frappe.ui.form.on("Item", {
	refresh(frm) {
		if (frm.is_new()) return;
		// A form refreshes often and the answer is slow: only the latest refresh adds the button.
		const ticket = (frm.__see_on_drawing = (frm.__see_on_drawing || 0) + 1);
		hub_erp.data.read("Exploded View", "hub_erp.exploded_view.api.drawings_for_part", { item_code: frm.doc.name }).then((drawings) => {
			if (ticket !== frm.__see_on_drawing || !drawings.length) return;
			const label = __("See it on the drawing");
			const open = (drawing) => {
				frappe.route_options = { callout: drawing.callouts[0] };
				frappe.set_route("exploded-view-viewer", drawing.view);
			};
			if (drawings.length === 1) {
				frm.add_custom_button(label, () => open(drawings[0]));
				return;
			}
			for (const drawing of drawings) {
				frm.add_custom_button(`${drawing.title} (${drawing.callouts.join(", ")})`, () => open(drawing), label);
			}
		});
	},
});
