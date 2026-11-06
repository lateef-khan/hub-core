// License: MIT
// The Pick List plug of the part scan (`part_scan.js`): ERPNext's own Pick List for a delivery, in ERPNext's own Scan
// Mode. The packer scans into Hub Core's "Scan Part" box; a scan counts into ERPNext's Picked Qty (in Stock UOM) up to
// the line's Qty (in Stock UOM), the quantity Scan Mode's submit check wants (ERPNext's own scanner caps at the Qty in
// the line's UOM). ERPNext's Prompt Qty asks how many packages. ERPNext's Scan Mode check stays the gate on submit.
//
// A Pick List for any other purpose, or with Scan Mode off, keeps ERPNext's own scan box and is left as ERPNext has it.
hub_erp.part_scan.attach({
	doctype: "Pick List",
	label: "Pick List",
	in_flow: (doc) => doc.docstatus === 0 && doc.purpose === "Delivery" && Boolean(doc.scan_mode),
	flow_fields: ["purpose", "scan_mode"],
	lines: "locations",
	count: "picked_qty",
	target: "stock_qty",
	prompt_qty: "prompt_qty",
	scan_field: "ship_queue_scan_part",
	// As ERPNext's own Pick List scan has it: a scanned serial number is not written on the line.
	scanner_options: { serial_no_field: "not_supported" },
	// With Pick Manually off, ERPNext finds the bins again on each save and drops each line not yet picked, so a save
	// in the middle of a pick could move the lines still to scan.
	after_scan: (frm) => {
		if (!frm.doc.pick_manually) frm.set_value("pick_manually", 1);
	},
});
