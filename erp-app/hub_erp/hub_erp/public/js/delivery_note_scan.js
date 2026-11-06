// License: MIT
// The Delivery Note plug of the part scan (`part_scan.js`): the draft notes that the ship queue's "Print pick sheets"
// makes. shipping/scan.py marks the note with `ship_queue_scan` and refuses its submit until every stock line is
// scanned. The packer scans into the note's "Scan Part" box; the Scanned Qty of a line counts stock units up to the
// line's Qty in Stock UOM. With the note's "Prompt Qty" on, a scan asks how many packages, as ERPNext's Prompt Qty does
// in a Pick List.
//
// A note made any other way keeps ERPNext's own scan box and is left as ERPNext has it.
hub_erp.part_scan.attach({
	doctype: "Delivery Note",
	label: "Delivery Note",
	in_flow: (doc) => doc.docstatus === 0 && Boolean(doc.ship_queue_scan),
	lines: "items",
	count: "scanned_qty",
	target: "stock_qty",
	prompt_qty: "ship_queue_prompt_qty",
	scan_field: "ship_queue_scan_part",
	// A submitted pick sheet still shows what was scanned.
	refresh: (frm) => frm.fields_dict.items.grid.set_column_disp("scanned_qty", Boolean(frm.doc.ship_queue_scan)),
});
