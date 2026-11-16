// License: MIT
// The Short button of the pack flow (server side `shipping/short.py`): on each line of a draft pick sheet, for a part
// that ran out halfway. One dialog asks how many are missing (default: what is not scanned yet) and says what happens;
// the server unreserves the line, makes and submits a Stock Entry (Material Issue) of the missing units and cuts the
// pick sheet down or deletes it, as Stock Settings > "Ship Queue: Partly Reserved Orders" says.
(() => {
	const TOLERANCE = 1e-6;

	const in_flow = (frm) => frm.doc.docstatus === 0 && Boolean(frm.doc.ship_queue_scan);

	frappe.ui.form.on("Delivery Note", {
		refresh(frm) {
			frm.fields_dict.items.grid.set_column_disp("ship_queue_short", in_flow(frm));
		},
	});

	frappe.ui.form.on("Delivery Note Item", {
		async ship_queue_short(frm, cdt, cdn) {
			if (!in_flow(frm)) return;

			const row = frappe.get_doc(cdt, cdn);
			const scanned = flt(row.scanned_qty);
			const missing = flt(row.stock_qty) - scanned;
			if (missing <= TOLERANCE) {
				frappe.msgprint(__("Nothing is short on {0}: all {1} are scanned.", [row.item_code, flt(row.stock_qty)]));
				return;
			}

			// The server reads the scanned quantity the note was saved with.
			if (frm.is_dirty()) await frm.save();

			frappe.prompt(
				[
					{
						fieldtype: "HTML",
						options: `<p>${__("{0} of {1} {2} are scanned.", [scanned, flt(row.stock_qty), frappe.utils.escape_html(row.item_code)])}</p>
							<ul>
								<li>${__("The hold on this line is removed.")}</li>
								<li>${__("A Stock Entry (Material Issue) takes the missing units out of stock.")}</li>
								<li>${__('Stock Settings > "Ship Queue: Partly Reserved Orders" decides the rest. "Ship whole orders only": this note is deleted and the order goes back to Back ordered. "Allow part shipments": this note ships what is scanned and the rest goes to Back ordered.')}</li>
							</ul>`,
					},
					{ fieldname: "qty", fieldtype: "Float", label: __("How many are missing?"), default: missing, reqd: 1 },
				],
				async ({ qty }) => {
					const result = await hub_erp.data.act(
						"hub_erp.shipping.short.mark_short",
						{ delivery_note: frm.doc.name, line: row.name, qty },
						{ clears: ["Delivery Note", "Stock Entry", "Sales Order"] }
					);

					frappe.show_alert({
						message: __("Stock Entry {0} took the missing units out of stock.", [
							frappe.utils.get_form_link("Stock Entry", result.stock_entry, true),
						]),
						indicator: "green",
					});

					if (result.outcome === "deleted") frappe.set_route("List", "Delivery Note");
					else frm.reload_doc();
				},
				__("{0} is short", [row.item_code]),
				__("Mark short")
			);
		},
	});
})();
