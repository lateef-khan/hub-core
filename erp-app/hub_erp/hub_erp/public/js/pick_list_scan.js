// License: MIT
// The Pick List plug of the part scan (`part_scan.js`): the ERP's own Pick List for a delivery, in the ERP's own Scan
// Mode. The packer scans into Hub Core's "Scan Part" box; a scan counts into the ERP's Picked Qty (in Stock UOM) up to
// the line's Qty (in Stock UOM), the quantity Scan Mode's submit check wants (the ERP's own scanner caps at the Qty in
// the line's UOM). The ERP's Prompt Qty asks how many packages. The ERP's Scan Mode check stays the gate on submit.
//
// The tracking and the finish are the same flow as a Delivery Note's (`pack_finish.js`): the carrier label's tracking
// barcode goes into "Scan Tracking", and when every part is picked and tracking is in (or "No tracking" was given) the
// server finishes the list: it submits the list, makes the Delivery Note with the ERP's own `create_delivery`, puts the
// tracking on it and submits it (shipping/finish.py). A Delivery Note for a Pickup point is made but not submitted: it
// waits for Hand over. A Pick List has no field for tracking, so the number and the
// Transporter wait in Hub Core's own fields on the list.
//
// A Pick List for any other purpose, or with Scan Mode off, keeps the ERP's own scan box and is left as the ERP has it.
(() => {
	const in_flow = (doc) => doc.docstatus === 0 && doc.purpose === "Delivery" && Boolean(doc.scan_mode);

	const FINISH = "hub_erp.shipping.finish.finish_pick_list";

	// The server reads the list as saved, so a form with changes (Pick Manually, the Transporter) is saved first. It waits
	// for the scans still being written.
	function finish(frm, { no_tracking }) {
		const saved = frm.is_new() || frm.is_dirty() ? frm.save() : Promise.resolve();

		return saved
			.then(() =>
				hub_erp.part_scan.enqueue(frm, () =>
					hub_erp.part_scan.call(FINISH, { name: frm.doc.name, no_tracking: no_tracking ? 1 : 0 })
				)
			)
			.then((answer) => {
				const waiting = new Set(answer.hand_over || []);
				const names = (notes) => notes.map(frappe.utils.escape_html).join(", ");
				const list = frappe.utils.escape_html(answer.pick_list);
				const sent = names(answer.delivery_notes.filter((note) => !waiting.has(note)));
				const held = names([...waiting]);
				let message;
				if (!waiting.size) {
					message = __("Done. {0} and Delivery Note {1} are submitted. Scan the next sheet.", [list, sent]);
				} else if (sent) {
					message = __(
						"Done. {0} and Delivery Note {1} are submitted. Delivery Note {2} waits for Hand over. Scan the next sheet.",
						[list, sent, held]
					);
				} else {
					message = __("Done. {0} is submitted. Delivery Note {1} waits for Hand over. Scan the next sheet.", [
						list,
						held,
					]);
				}
				frappe.show_alert({ message, indicator: "green" });

				return frm.reload_doc();
			});
	}

	const pack = hub_erp.pack_finish.attach({
		doctype: "Pick List",
		in_flow,
		part_field: "ship_queue_scan_part",
		tracking_field: "ship_queue_scan_tracking",
		number_field: "ship_queue_tracking_no",
		carrier_field: "ship_queue_transporter",
		no_carrier_message: __("No Transporter yet. Choose it in the Transporter field."),
		server_args: { doctype: "Pick List" },
		finish,
	});

	hub_erp.part_scan.attach({
		doctype: "Pick List",
		in_flow,
		flow_fields: ["purpose", "scan_mode"],
		lines: "locations",
		count: "picked_qty",
		target: "stock_qty",
		prompt_qty: "prompt_qty",
		scan_field: "ship_queue_scan_part",
		// As the ERP's own Pick List scan has it: a scanned serial number is not written on the line.
		scanner_options: { serial_no_field: "not_supported" },
		refresh: pack.refresh,
		// With Pick Manually off, the ERP finds the bins again on each save and drops each line not yet picked, so a save
		// in the middle of a pick could move the lines still to scan.
		after_scan: (frm) => {
			if (!frm.doc.pick_manually) frm.set_value("pick_manually", 1);
		},
		after_save: pack.after_save,
		skip_tracking: pack.skip_tracking,
	});
})();
