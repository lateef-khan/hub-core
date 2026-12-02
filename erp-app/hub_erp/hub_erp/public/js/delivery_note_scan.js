// License: MIT
// The Delivery Note plug of the part scan (`part_scan.js`): the draft notes that the ship queue's "Print pick sheets"
// makes. shipping/scan.py marks the note with `ship_queue_scan` and refuses its submit until every stock line is
// scanned. The packer scans into the note's "Scan Part" box; the Scanned Qty of a line counts stock units up to the
// line's Qty in Stock UOM. With the note's "Prompt Qty" on, a scan asks how many packages, as the ERP's Prompt Qty does
// in a Pick List.
//
// The tracking and the finish are the same flow for a note (`pack_finish.js`): the carrier label's tracking barcode goes
// into "Scan Tracking", which fills the ERP's Transport Receipt No, and the note is submitted by itself when every part
// is scanned and tracking is in, or the "No tracking" code was scanned.
//
// A Pickup point's pick sheet (`ship_queue_hand_over`) is scanned the same way but is not submitted by the finish and has
// no tracking: the Hand over button (`delivery_note.js`) submits it when the buyer collects the goods.
//
// A note made any other way keeps the ERP's own scan box and is left as the ERP has it.
(() => {
	const in_flow = (doc) => doc.docstatus === 0 && Boolean(doc.ship_queue_scan);

	const pack = hub_erp.pack_finish.attach({
		doctype: "Delivery Note",
		in_flow,
		part_field: "ship_queue_scan_part",
		tracking_field: "ship_queue_scan_tracking",
		number_field: "lr_no",
		carrier_field: "transporter",
		carrier_name_field: "transporter_name",
		waits_for_hand_over: (doc) => Boolean(doc.ship_queue_hand_over),
	});

	hub_erp.part_scan.attach({
		doctype: "Delivery Note",
		in_flow,
		lines: "items",
		count: "scanned_qty",
		target: "stock_qty",
		prompt_qty: "ship_queue_prompt_qty",
		scan_field: "ship_queue_scan_part",
		refresh: (frm) => {
			// A submitted pick sheet still shows what was scanned.
			frm.fields_dict.items.grid.set_column_disp("scanned_qty", Boolean(frm.doc.ship_queue_scan));
			pack.refresh(frm);
		},
		after_save: pack.after_save,
		skip_tracking: pack.skip_tracking,
	});
})();
