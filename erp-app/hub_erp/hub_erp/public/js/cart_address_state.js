// License: MIT
// Webshop's New Address pop-up on /cart (webshop's templates/includes/cart/cart_address.html): its State box is the drop-down of
// state_select.js, on the pop-up's country (docs/erp-app/state-province.md). Webshop makes the pop-up when its "New Address" button
// (`.btn-new-address`) is clicked; the framework version 16 names the shown dialog `cur_dialog` and says so with `frappe.ui.Dialog:shown`.
// Loaded by `web_include_js` (hooks.py), after state_select.js.
$(document).on("click", ".btn-new-address", () => {
	$(document).one("frappe.ui.Dialog:shown", () => {
		const fields = window.cur_dialog?.fields_dict;
		if (fields) hub_erp.state_select.box(fields.state, fields.country);
	});
});
