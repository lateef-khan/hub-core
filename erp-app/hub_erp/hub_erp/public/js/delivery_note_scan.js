// License: MIT
// The part scan check of the draft Delivery Notes that the ship queue's "Print pick sheets" makes (hooks.py
// `doctype_js`; shipping/scan.py marks the note with `ship_queue_scan` and refuses its submit until every stock line is
// scanned). The packer scans each part's package, or types its part number, into the "Scan Part" box, with
// ERPNext's own `erpnext.utils.BarcodeScanner`.
//
// One scan counts one package: one unit, or one pack when the Item Barcode has a UOM (a carton). The Scanned Qty of a
// line counts stock units and is capped at the line's Qty in Stock UOM, so a pack scan counts what is in the pack.
// With the note's "Prompt Qty" on, a scan asks how many packages, as ERPNext's Prompt Qty does in a Pick List.
//
// A note made any other way keeps ERPNext's own scan box and is left as ERPNext has it.
(() => {
	frappe.ui.form.on("Delivery Note", {
		refresh(frm) {
			const checked = Boolean(frm.doc.ship_queue_scan) && frm.doc.docstatus === 0;

			// ERPNext's own box adds a row for any part and +1 to any qty, which is what this check is there to stop.
			frm.set_df_property("scan_barcode", "hidden", checked ? 1 : 0);

			frm.fields_dict.items.grid.set_column_disp("scanned_qty", Boolean(frm.doc.ship_queue_scan));
		},

		ship_queue_scan_part(frm) {
			if (!frm.doc.ship_queue_scan) return;

			new (part_scanner())({
				frm,
				scan_field_name: "ship_queue_scan_part",
				// Finds a part by its Item Barcode as ERPNext does, and by its typed part number too.
				scan_api: "hub_erp.shipping.scan.scan_part",
				qty_field: "scanned_qty",
				// Keeps the line's own UOM as it is when a pack is scanned.
				max_qty_field: "stock_qty",
				dont_allow_new_row: 1,
				prompt_qty: frm.doc.ship_queue_prompt_qty,
			})
				.process_scan()
				.catch(() => {});
		},
	});

	// Stock units still to scan on a line.
	const left = (row) => flt(row.stock_qty) - flt(row.scanned_qty);

	// Quantities are floats: a difference smaller than this is rounding.
	const TOLERANCE = 1e-6;

	// The scanner of this note: ERPNext's, counting in stock units a package at a time, with a clear refusal for a part
	// that is not on the note, a part that is complete and a count that goes past the line, and with no bin step (a bin is
	// not a part, and the lines keep the bin the stock is reserved in).
	function part_scanner() {
		return class PartScanner extends erpnext.utils.BarcodeScanner {
			constructor(opts) {
				super(opts);
				this.has_last_scanned_warehouse = false;
				this.stock_qty_per_scan = 1;
			}

			update_table(data) {
				const rows = (this.frm.doc[this.items_table_name] || []).filter((row) => row.item_code === data.item_code);
				const most_left = Math.max(0, ...rows.map(left));
				this.stock_qty_per_scan = flt(data.stock_qty_per_scan) || 1;

				if (most_left + TOLERANCE >= this.stock_qty_per_scan) return super.update_table(data);

				this.refuse(
					!data.item_code
						? __("Scan a part, not a bin.")
						: !rows.length
							? __("{0} is not on this Delivery Note.", [data.item_code])
							: most_left <= TOLERANCE
								? __("All {0} are scanned already.", [data.item_code])
								: __("One scan of {0} counts {1}, and only {2} are left to scan.", [
										data.item_code,
										this.stock_qty_per_scan,
										most_left,
									])
				);
				return Promise.reject();
			}

			// The first line of the part that has room for one more scan.
			get_row_to_modify_on_scan(item_code) {
				return (this.frm.doc[this.items_table_name] || []).find(
					(row) => row.item_code === item_code && left(row) + TOLERANCE >= this.stock_qty_per_scan
				);
			}

			// One package a scan, or as many as the packer enters, never more than the line has left. ERPNext's own
			// version has no cap on an entered count and opens its quantity dialog when the form has lines.
			set_item(row, item_code) {
				const add = (packages) => {
					const qty = packages * this.stock_qty_per_scan;
					if (!(qty > 0) || qty > left(row) + TOLERANCE) {
						this.refuse(__("{0} is more than the {1} left to scan of {2}.", [qty, left(row), item_code]));
						return 0;
					}

					frappe.flags.trigger_from_barcode_scanner = true;
					const scanned = flt(row[this.qty_field]) + qty;
					return frappe.model.set_value(row.doctype, row.name, this.qty_field, scanned).then(() => qty);
				};

				if (!this.prompt_qty) return Promise.resolve(add(1));

				return new Promise((resolve) => {
					frappe.prompt(
						{
							fieldname: "value",
							fieldtype: "Float",
							label: __("How many packages of {0}?", [item_code]),
							default: 1,
							reqd: 1,
						},
						({ value }) => resolve(add(flt(value))),
						__("Quantity")
					);
				});
			}

			show_scan_message(idx, is_existing_row, qty) {
				if (qty) super.show_scan_message(idx, is_existing_row, qty);
			}

			refuse(message) {
				this.show_alert(message, "red");
				this.clean_up();
			}
		};
	}
})();
