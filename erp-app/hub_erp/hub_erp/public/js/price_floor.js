// License: MIT
// The Quick Price of a Sales Order and Quotation line (hooks.py `doctype_js`, public so both forms load it): the field of a line
// that picks a price list. Picking one fills the line's Rate with the item's price on that list, from the server
// (price_floor/list_price.py), so the lookup is ERPNext's own: unit, date, customer, currency. Rate stays a field a person types in;
// the lowest price allowed is held on save (price_floor/check.py), not here. When Rate stops being the price the pick
// filled, the pick is cleared, so a line never says Dealer next to a price that is not the Dealer price.
// Both forms list this file, and it is loaded again for the second one, so it registers its handlers once.
frappe.provide("hub_erp.price_floor");

hub_erp.price_floor.METHOD = "hub_erp.price_floor.list_price.line_price";
// The rate each line's pick filled, by line name.
hub_erp.price_floor.filled = hub_erp.price_floor.filled || {};

hub_erp.price_floor.pick = async function (frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (!row.quick_price_list || !row.item_code) return;

	const price_list = row.quick_price_list;
	const rate = await hub_erp.data.read("Item Price", hub_erp.price_floor.METHOD, {
		doc: JSON.stringify(frm.doc),
		child_name: cdn,
		price_list,
	});

	if (rate === null || rate === undefined) {
		frappe.msgprint(
			__("{0} has no price on {1}.", [row.item_code, price_list])
		);
		delete hub_erp.price_floor.filled[cdn];
		return frappe.model.set_value(cdt, cdn, "quick_price_list", "");
	}

	hub_erp.price_floor.filled[cdn] = flt(rate);
	return frappe.model.set_value(cdt, cdn, "rate", rate);
};

hub_erp.price_floor.rate_changed = function (frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (!row.quick_price_list || flt(row.rate) === hub_erp.price_floor.filled[cdn]) return;

	delete hub_erp.price_floor.filled[cdn];
	frappe.model.set_value(cdt, cdn, "quick_price_list", "");
};

hub_erp.price_floor.line_events = {
	quick_price_list: hub_erp.price_floor.pick,
	rate: hub_erp.price_floor.rate_changed,
};

hub_erp.price_floor.form_events = {
	setup(frm) {
		frm.set_query("quick_price_list", "items", () => ({ filters: { selling: 1, enabled: 1 } }));
	},
};

if (!hub_erp.price_floor.registered) {
	hub_erp.price_floor.registered = true;
	for (const doctype of ["Sales Order", "Quotation"]) {
		frappe.ui.form.on(doctype, hub_erp.price_floor.form_events);
		frappe.ui.form.on(`${doctype} Item`, hub_erp.price_floor.line_events);
	}
}
