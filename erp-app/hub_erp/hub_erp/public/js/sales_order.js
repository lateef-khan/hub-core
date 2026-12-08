// License: MIT
// The Sales Order form (hooks.py `doctype_js`): an order that bills a Warranty Claim shows the Case path bar (case_path.js) and, while
// items are still to go out and it is not Awaiting payment, the button "Ship items", the Delivery Note that the ERP's own Create > Delivery Note opens.
// An order that ships through its pick sheet has no Ship items: the server refuses a note made by hand for it
// (shipping/manual_note.py, which sets `ships_by_pick_sheet`).
// A new Set Fulfillment Point on the order moves every line to it, as the ERP's Set Source Warehouse does for line warehouses
// (shipping/fulfillment_points.py fills a line that has none on save).
frappe.provide("hub_erp.service");

// Whether the order has an item that is not delivered yet and is not sent out by the supplier, as the ERP's own button asks.
hub_erp.service.has_items_to_ship = (doc) =>
	(doc.items || []).some((item) => !item.delivered_by_supplier && flt(item.qty) > flt(item.delivered_qty));

frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		if (!frm.doc.warranty_claim) return;
		hub_erp.service.show_case_path(frm);
		if (frm.doc.docstatus !== 1 || ["Closed", "On Hold"].includes(frm.doc.status)) return;
		const by_pick_sheet = Boolean(frm.doc.__onload?.ships_by_pick_sheet);
		if (!by_pick_sheet && frm.doc.ship_stage !== "Awaiting payment" && hub_erp.service.has_items_to_ship(frm.doc)) {
			frm.add_custom_button(__("Ship items"), () =>
				frappe.model.open_mapped_doc({
					method: "erpnext.selling.doctype.sales_order.sales_order.make_delivery_note",
					frm: frm,
				})
			);
		}
	},
	set_fulfillment_point(frm) {
		const point = frm.doc.set_fulfillment_point;
		if (!point) return;
		for (const row of frm.doc.items || []) {
			frappe.model.set_value(row.doctype, row.name, "fulfillment_point", point);
		}
	},
});
