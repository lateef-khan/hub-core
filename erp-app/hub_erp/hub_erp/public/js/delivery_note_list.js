// License: MIT
// The title of a Delivery Note, in the list and on the form (hooks.py `doctype_list_js`): a pick sheet says "Pick sheet",
// not "Draft". A pick sheet is the draft that the ship queue's "Print pick sheets" made and marked for the part scan
// (shipping/scan.py `SCAN_FLAG`); it has the order's number, and "Draft" made staff read it as a new delivery note. Any
// other draft still says "Draft". The framework loads this after the ERP's own list script and wraps what it finds.
(() => {
	const settings = (frappe.listview_settings["Delivery Note"] ||= {});
	const erpnext_indicator = settings.get_indicator;
	settings.add_fields = [...(settings.add_fields || []), "ship_queue_scan"];
	// The framework's own "Draft" comes before `get_indicator` unless this is set, so the draft title is given here.
	settings.has_indicator_for_draft = 1;
	settings.get_indicator = (doc) => {
		if (doc.docstatus === 0 && doc.ship_queue_scan) return [__("Pick sheet"), "orange", "ship_queue_scan,=,1|docstatus,=,0"];
		if (doc.docstatus === 0) return [__("Draft"), "red", "docstatus,=,0"];
		return erpnext_indicator?.(doc);
	};
})();
