(() => {
	const settings = (frappe.listview_settings["Delivery Note"] ||= {});
	const erpnext_indicator = settings.get_indicator;
	settings.add_fields = [...(settings.add_fields || []), "ship_queue_scan"];
	settings.has_indicator_for_draft = 1;
	settings.get_indicator = (doc) => {
		if (doc.docstatus === 0 && doc.ship_queue_scan) return [__("Pick sheet"), "orange", "ship_queue_scan,=,1|docstatus,=,0"];
		if (doc.docstatus === 0) return [__("Draft"), "red", "docstatus,=,0"];
		return erpnext_indicator?.(doc);
	};
})();
