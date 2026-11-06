// License: MIT
// The part scan of the pack flow, written once for each document a packer packs from (hooks.py `doctype_js` loads this
// file before the document's plug). A plug is a few values for one DocType; `hub_erp.part_scan.attach(plug)` puts the
// scan on that form:
//
// - `doctype`: the DocType, and what the messages call the document ("X is not on this Delivery Note.").
// - `in_flow(doc)`: whether the document is in the pack flow. Only then is it scanned, and ERPNext's own Scan Barcode box
//   is hidden: it adds a row for any part and +1 to any qty (both boxes on one form would count each scan twice).
// - `lines`, `count`, `target`: the lines table, the field a scan counts into, and the field it may not go past. Both
//   count stock units.
// - `scan_field`: the box the packer scans into. `prompt_qty`: the switch that asks how many after each scan.
// - Optional: `flow_fields` (fields whose change can move the document in or out of the flow), `refresh(frm)`,
//   `after_scan(frm)` (runs after each counted scan) and `scanner_options` (more options for ERPNext's scanner).
//
// The packer scans each part's package, or types its part number, with ERPNext's own `erpnext.utils.BarcodeScanner`.
// One scan counts one package: one unit, or one pack when the Item Barcode has a UOM (a carton). The count is in stock
// units and is capped at the target, so a pack scan counts what is in the pack. With Prompt Qty on, a scan asks how
// many packages. A part that is not on the document, a part that is complete and a count past the line are refused; a
// scan never adds a line, and there is no bin step (a bin is not a part, and the lines keep their bins). Text that is no
// part but the number of another open pick sheet opens that sheet (shipping/scan.py `scan_part`), so after one order the
// packer scans the next sheet's number into the same box. A sheet opens with the cursor in that box.
(() => {
	frappe.provide("hub_erp.part_scan");

	hub_erp.part_scan.attach = function (plug) {
		const in_flow = (frm) => Boolean(plug.in_flow(frm.doc));

		const toggle_erpnext_box = (frm) => frm.set_df_property("scan_barcode", "hidden", in_flow(frm) ? 1 : 0);

		const events = {
			// Frappe runs this each time the form is shown, also when the packer comes back to a sheet opened before. The
			// packer scans the parts with no click.
			refresh(frm) {
				toggle_erpnext_box(frm);
				plug.refresh?.(frm);
				if (in_flow(frm)) frm.get_field(plug.scan_field)?.$input?.focus();
			},

			[plug.scan_field](frm) {
				if (!in_flow(frm)) return;

				new (part_scanner(plug))({
					frm,
					scan_field_name: plug.scan_field,
					// Finds a part by its Item Barcode as ERPNext does, and by its typed part number too.
					scan_api: "hub_erp.shipping.scan.scan_part",
					items_table_name: plug.lines,
					qty_field: plug.count,
					// Keeps the line's own UOM as it is when a pack is scanned.
					max_qty_field: plug.target,
					dont_allow_new_row: 1,
					prompt_qty: frm.doc[plug.prompt_qty],
					...plug.scanner_options,
				})
					.process_scan()
					// A scan that opened another sheet counted nothing, so it gives no row.
					.then((row) => row && plug.after_scan?.(frm))
					.catch(() => {});
			},
		};
		for (const field of plug.flow_fields || []) events[field] = toggle_erpnext_box;

		frappe.ui.form.on(plug.doctype, events);
	};

	// Quantities are floats: a difference smaller than this is rounding.
	const TOLERANCE = 1e-6;

	// The scanner of one plug: ERPNext's, counting in stock units a package at a time, with a clear refusal for a part that
	// is not on the document, a part that is complete and a count that goes past the line, and with no bin step.
	function part_scanner(plug) {
		// Stock units still to scan on a line.
		const left = (row) => flt(row[plug.target]) - flt(row[plug.count]);

		return class PartScanner extends erpnext.utils.BarcodeScanner {
			constructor(opts) {
				super(opts);
				this.has_last_scanned_warehouse = false;
				this.stock_qty_per_scan = 1;
			}

			update_table(data) {
				if (data.open_sheet) return this.open_sheet(data.open_sheet);

				const rows = (this.frm.doc[this.items_table_name] || []).filter((row) => row.item_code === data.item_code);
				const most_left = Math.max(0, ...rows.map(left));
				this.stock_qty_per_scan = flt(data.stock_qty_per_scan) || 1;

				if (most_left + TOLERANCE >= this.stock_qty_per_scan) return super.update_table(data);

				this.refuse(
					!data.item_code
						? __("Scan a part, not a bin.")
						: !rows.length
							? __("{0} is not on this {1}.", [data.item_code, __(plug.doctype)])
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

			// One package a scan, or as many as the packer enters, never more than the line has left. ERPNext's own version
			// has no cap on an entered count and opens its quantity dialog when the form has lines.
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

			// The text scanned is the number of another open pick sheet (`scan_part` answers `open_sheet`, the route). Scans
			// live in the browser until the form is saved, so a sheet left half scanned is saved first.
			open_sheet(route) {
				this.clean_up();
				const open = () => {
					frappe.set_route(...route);
				};
				return this.frm.is_dirty() ? this.frm.save().then(open) : Promise.resolve(open());
			}

			refuse(message) {
				this.show_alert(message, "red");
				this.clean_up();
			}
		};
	}
})();
