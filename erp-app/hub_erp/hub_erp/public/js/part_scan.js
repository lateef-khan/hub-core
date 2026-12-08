// License: MIT
// The part scan of the pack flow, written once for each document a packer packs from (hooks.py `doctype_js` loads this
// file before the document's plug). A plug is a few values for one DocType; `hub_erp.part_scan.attach(plug)` puts the
// scan on that form:
//
// - `doctype`: the DocType, and what the messages call the document ("X is not on this Delivery Note.").
// - `in_flow(doc)`: whether the document is in the pack flow. Only then is it scanned, and the ERP's own Scan Barcode box
//   is hidden: it adds a row for any part and +1 to any qty (both boxes on one form would count each scan twice).
// - `lines`, `count`, `target`: the lines table, the field a scan counts into, and the field it may not go past. Both
//   count stock units.
// - `scan_field`: the box the packer scans into. `prompt_qty`: the switch that asks how many after each scan.
// - Optional: `flow_fields` (fields whose change can move the document in or out of the flow), `refresh(frm)`,
//   `after_scan(frm)` (runs after each counted scan), `after_save(frm, answer)` (runs when the server has the scan: the
//   answer says which lines are still short), `skip_tracking(frm)` (the "No tracking" code was scanned; a document that
//   takes no tracking leaves it out) and `scanner_options` (more options for the ERP's scanner).
//
// The packer scans each part's package, or types its part number, with the ERP's own `erpnext.utils.BarcodeScanner`.
// One scan counts one package: one unit, or one pack when the Item Barcode has a UOM (a carton). The count is in stock
// units and is capped at the target, so a pack scan counts what is in the pack. With Prompt Qty on, a scan asks how
// many packages. A part that is not on the document, a part that is complete and a count past the line are refused; a
// scan never adds a line, and there is no bin step (a bin is not a part, and the lines keep their bins). Text that is no
// part but the number of another open pick sheet opens that sheet (shipping/scan.py `scan_part`), so after one order the
// packer scans the next sheet's number into the same box; the sheet's own number only says it is already open. A sheet
// opens with the cursor in that box.
//
// Each counted scan is written at once (shipping/scan.py `save_scan`): a light write of that one line, not a save of the
// form, so a fast scanner does not stall the form and a closed tab loses nothing. The writes go one after the other, in
// the order scanned. The server keeps the scan rules, so a write it refuses puts the line's count back. A save of the form
// waits for those writes: it writes the browser's counts, and a write still queued would add its scan a second time.
// A document the server does not have in the flow yet (a new one, or one whose `flow_fields` changed and are not saved)
// keeps its counts in the browser until the form is saved, as the ERP's own scan does.
(() => {
	frappe.provide("hub_erp.part_scan");

	// The server's method `method`, with no dialog to close: a refusal shows as a red message that goes away by itself
	// (scanning is done with no mouse) and rejects. Each method writes a scan on the note or the pick sheet.
	hub_erp.part_scan.call = function (method, args) {
		return hub_erp.data.act(method, args, { clears: ["Delivery Note", "Pick List"], silent: true }).catch((error) => {
			frappe.show_alert({ message: refusal(error?.answer), indicator: "red" });
			throw error;
		});
	};

	// The message `frappe.throw` sent, or the usual one when the answer has none (no connection, a server error).
	function refusal(r) {
		try {
			return JSON.parse(JSON.parse(r._server_messages)[0]).message;
		} catch {
			return __("The server did not take that scan.");
		}
	}

	// Runs `task` (a call to the server that gives a promise) when every task queued before it on this form is done, so
	// what the server answers is in the order of the scans.
	hub_erp.part_scan.enqueue = function (frm, task) {
		const done = (frm._hub_erp_writes || Promise.resolve()).then(task);
		frm._hub_erp_writes = done.catch(() => {});
		return done;
	};

	// Opens another open pick sheet (`route`, as shipping/scan.py `sheet_route` gives it). A form with changes is saved
	// first; when that save fails the packer stays on this sheet. This sheet's own number opens nothing: no save and no
	// reload, only a short message that it is already open.
	hub_erp.part_scan.open_sheet = function (frm, route) {
		const [, doctype, name] = route;
		if (doctype === frm.doctype && name === frm.doc.name) {
			frappe.show_alert({ message: __("{0} is already open.", [name]), indicator: "blue" });
			return Promise.resolve();
		}

		const open = () => {
			frappe.set_route(...route);
		};

		return frm.is_dirty() ? frm.save().then(open, () => {}) : Promise.resolve(open());
	};

	// Quantities are floats: a difference smaller than this is rounding.
	const TOLERANCE = 1e-6;

	// Whether the server has the document in the flow as the browser shows it, so a scan can be written at once.
	const saved_in_flow = (frm) => !frm.is_new() && frm._hub_erp_flow_changed !== frm.doc.name;

	hub_erp.part_scan.attach = function (plug) {
		const in_flow = (frm) => Boolean(plug.in_flow(frm.doc));

		const toggle_erpnext_box = (frm) => frm.set_df_property("scan_barcode", "hidden", in_flow(frm) ? 1 : 0);

		const events = {
			// The framework runs this each time the form is shown, also when the packer comes back to a sheet opened before. The
			// packer scans the parts with no click.
			refresh(frm) {
				toggle_erpnext_box(frm);
				plug.refresh?.(frm);
				if (in_flow(frm)) frm.get_field(plug.scan_field)?.$input?.focus();
			},

			validate(frm) {
				return frm._hub_erp_writes;
			},

			after_save(frm) {
				frm._hub_erp_flow_changed = null;
			},

			[plug.scan_field](frm) {
				if (!in_flow(frm)) return;

				const scanner = new (part_scanner(plug))({
					frm,
					scan_field_name: plug.scan_field,
					// Finds a part by its Item Barcode as the ERP does, and by its typed part number too.
					scan_api: "hub_erp.shipping.scan.scan_part",
					items_table_name: plug.lines,
					qty_field: plug.count,
					// Keeps the line's own UOM as it is when a pack is scanned.
					max_qty_field: plug.target,
					dont_allow_new_row: 1,
					prompt_qty: frm.doc[plug.prompt_qty],
					...plug.scanner_options,
				});

				scanner
					.process_scan()
					// A scan that opened another sheet or gave the No tracking code counted nothing, so it gives no row.
					.then((row) => {
						if (!row) return;

						plug.after_scan?.(frm);
						return scanner.saved;
					})
					.then((answer) => answer && plug.after_save?.(frm, answer))
					.catch(() => {});
			},
		};
		for (const field of plug.flow_fields || []) {
			events[field] = (frm) => {
				frm._hub_erp_flow_changed = frm.doc.name;
				toggle_erpnext_box(frm);
			};
		}

		frappe.ui.form.on(plug.doctype, events);
	};

	// The scanner of one plug: the ERP's, counting in stock units a package at a time, with a clear refusal for a part that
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
				if (data.no_tracking) return this.skip_tracking();

				const rows = (this.frm.doc[this.items_table_name] || []).filter((row) => row.item_code === data.item_code);
				const most_left = Math.max(0, ...rows.map(left));
				this.stock_qty_per_scan = flt(data.stock_qty_per_scan) || 1;

				if (most_left + TOLERANCE >= this.stock_qty_per_scan) return super.update_table(data);

				this.refuse(this.no_room_message(data.item_code, rows, most_left));
				return Promise.reject();
			}

			// Why a scan that the lines of its part have no room for is refused.
			no_room_message(item_code, rows, most_left) {
				if (!item_code) return __("Scan a part, not a bin.");
				if (!rows.length) return __("{0} is not on this {1}.", [item_code, __(plug.doctype)]);
				if (most_left <= TOLERANCE) return __("All {0} are scanned already.", [item_code]);
				return __("One scan of {0} counts {1}, and only {2} are left to scan.", [item_code, this.stock_qty_per_scan, most_left]);
			}

			// The first line of the part that has room for one more scan.
			get_row_to_modify_on_scan(item_code) {
				return (this.frm.doc[this.items_table_name] || []).find(
					(row) => row.item_code === item_code && left(row) + TOLERANCE >= this.stock_qty_per_scan
				);
			}

			// One package a scan, or as many as the packer enters, never more than the line has left. The ERP's own version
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
					return frappe.model.set_value(row.doctype, row.name, this.qty_field, scanned).then(() => {
						this.saved = this.save(row, qty);
						return qty;
					});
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

			// Writes the scan at once. Answers with what the server says (the line's count, the lines still short), or with
			// nothing when it refused: then the line goes back to the count it had.
			save(row, qty) {
				const { frm } = this;
				if (!saved_in_flow(frm)) return Promise.resolve();

				const queued = (frm._hub_erp_queued ||= {});
				queued[row.name] = flt(queued[row.name]) + qty;
				const done = () => {
					queued[row.name] -= qty;
				};

				return hub_erp.part_scan
					.enqueue(frm, () =>
						hub_erp.part_scan.call("hub_erp.shipping.scan.save_scan", {
							doctype: plug.doctype,
							name: frm.doc.name,
							row: row.name,
							qty,
						})
					)
					.then(
						(answer) => {
							done();
							const count = flt(answer.count) + queued[row.name];
							if (Math.abs(count - flt(row[this.qty_field])) > TOLERANCE) this.show_count(row, count);
							return answer;
						},
						() => {
							done();
							this.show_count(row, flt(row[this.qty_field]) - qty);
						}
					);
			}

			show_count(row, count) {
				row[this.qty_field] = count;
				this.frm.refresh_field(this.items_table_name);
			}

			show_scan_message(idx, is_existing_row, qty) {
				if (qty) super.show_scan_message(idx, is_existing_row, qty);
			}

			// The text scanned is the number of another open pick sheet (`scan_part` answers `open_sheet`, the route).
			open_sheet(route) {
				this.clean_up();
				return hub_erp.part_scan.open_sheet(this.frm, route);
			}

			// The text scanned is the "No tracking" code (`scan_part` answers `no_tracking`): the plug finishes the order with
			// no tracking, or refuses it when its document has none.
			skip_tracking() {
				this.clean_up();
				if (!plug.skip_tracking) {
					this.refuse(__("A {0} takes no tracking scan.", [__(plug.doctype)]));
					return Promise.reject();
				}

				return plug.skip_tracking(this.frm).then(() => {});
			}

			refuse(message) {
				this.show_alert(message, "red");
				this.clean_up();
			}
		};
	}
})();
