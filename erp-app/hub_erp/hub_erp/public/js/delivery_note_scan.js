// License: MIT
// The part scan check of the draft Delivery Notes that the ship queue's "Print pick sheets" makes (hooks.py
// `doctype_js`; shipping/scan.py marks the note with `ship_queue_scan` and refuses its submit until every stock line is
// scanned). The packer scans each part's package, or types its part number, into the "Scan Part" box. Each scan adds
// one to the line's Scanned Qty, with ERPNext's own `erpnext.utils.BarcodeScanner`.
//
// A note made any other way keeps ERPNext's own scan box and is left as ERPNext has it.
frappe.ui.form.on("Delivery Note", {
	refresh(frm) {
		const checked = Boolean(frm.doc.ship_queue_scan) && frm.doc.docstatus === 0;

		// ERPNext's own box adds a row for any part and +1 to any qty, which is what this check is there to stop.
		frm.set_df_property("scan_barcode", "hidden", checked ? 1 : 0);

		frm.fields_dict.items.grid.set_column_disp("scanned_qty", Boolean(frm.doc.ship_queue_scan));
	},

	ship_queue_scan_part(frm) {
		if (!frm.doc.ship_queue_scan) return;

		// ERPNext sends a scan to its quantity dialog when the form has lines; this check counts one scan at a time.
		frm.has_items = false;

		new (part_scanner())({
			frm,
			scan_field_name: "ship_queue_scan_part",
			// Finds a part by its Item Barcode as ERPNext does, and by its typed part number too.
			scan_api: "hub_erp.shipping.scan.scan_part",
			qty_field: "scanned_qty",
			max_qty_field: "qty",
			// Every line of this note has a quantity to reach, so it always caps the scans.
			demand_ref_fields: ["item_code"],
			dont_allow_new_row: 1,
		})
			.process_scan()
			.catch(() => {});
	},
});

// The scanner of this note: ERPNext's, with a clear refusal for a part that is not on the note or is complete, and
// with no bin step (a bin is not a part, and the lines keep the bin the stock is reserved in).
function part_scanner() {
	return class PartScanner extends erpnext.utils.BarcodeScanner {
		constructor(opts) {
			super(opts);
			this.has_last_scanned_warehouse = false;
		}

		update_table(data) {
			const rows = (this.frm.doc[this.items_table_name] || []).filter((row) => row.item_code === data.item_code);
			const open = rows.some((row) => flt(row[this.qty_field]) < flt(row[this.max_qty_field]));
			if (open) return super.update_table(data);

			this.show_alert(
				rows.length
					? __("All {0} are scanned already.", [data.item_code])
					: __("{0} is not on this Delivery Note.", [data.item_code]),
				"red"
			);

			this.clean_up();
			return Promise.reject();
		}
	};
}
