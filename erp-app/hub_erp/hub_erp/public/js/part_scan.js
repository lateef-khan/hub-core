(() => {
	frappe.provide("hub_erp.part_scan");

	hub_erp.part_scan.call = function (method, args) {
		return hub_erp.data.act(method, args, { clears: ["Delivery Note", "Pick List"], silent: true }).catch((error) => {
			frappe.show_alert({ message: refusal(error?.answer), indicator: "red" });
			throw error;
		});
	};

	function refusal(r) {
		try {
			return JSON.parse(JSON.parse(r._server_messages)[0]).message;
		} catch {
			return __("The server did not take that scan.");
		}
	}

	hub_erp.part_scan.enqueue = function (frm, task) {
		const done = (frm._hub_erp_writes || Promise.resolve()).then(task);
		frm._hub_erp_writes = done.catch(() => {});
		return done;
	};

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

	const TOLERANCE = 1e-6;

	const saved_in_flow = (frm) => !frm.is_new() && frm._hub_erp_flow_changed !== frm.doc.name;

	const keep_form_unchanged = (box) => {
		box.set_model_value = (value) => {
			box.last_value = value;
			return frappe.model.set_value(box.doctype, box.docname, box.df.fieldname, value, box.df.fieldtype, true);
		};
	};

	hub_erp.part_scan.attach = function (plug) {
		const in_flow = (frm) => Boolean(plug.in_flow(frm.doc));

		const toggle_erpnext_box = (frm) => frm.set_df_property("scan_barcode", "hidden", in_flow(frm) ? 1 : 0);

		const events = {
			refresh(frm) {
				toggle_erpnext_box(frm);
				plug.refresh?.(frm);
				if (!in_flow(frm)) return;

				const box = frm.get_field(plug.scan_field);
				if (!box) return;
				keep_form_unchanged(box);
				box.$input?.focus();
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
					scan_api: "hub_erp.shipping.scan.scan_part",
					items_table_name: plug.lines,
					qty_field: plug.count,
					max_qty_field: plug.target,
					dont_allow_new_row: 1,
					prompt_qty: frm.doc[plug.prompt_qty],
					...plug.scanner_options,
				});

				scanner
					.process_scan()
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

	function part_scanner(plug) {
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

			no_room_message(item_code, rows, most_left) {
				if (!item_code) return __("Scan a part, not a bin.");
				if (!rows.length) return __("{0} is not on this {1}.", [item_code, __(plug.doctype)]);
				if (most_left <= TOLERANCE) return __("All {0} are scanned already.", [item_code]);
				return __("One scan of {0} counts {1}, and only {2} are left to scan.", [item_code, this.stock_qty_per_scan, most_left]);
			}

			get_row_to_modify_on_scan(item_code) {
				return (this.frm.doc[this.items_table_name] || []).find(
					(row) => row.item_code === item_code && left(row) + TOLERANCE >= this.stock_qty_per_scan
				);
			}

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

			open_sheet(route) {
				this.clean_up();
				return hub_erp.part_scan.open_sheet(this.frm, route);
			}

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
