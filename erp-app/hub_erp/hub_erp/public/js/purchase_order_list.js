// License: MIT
// Tells a draft Purchase Order that was sent to the supplier ("Sent") from one that was not ("Draft"), in the list
// and on the form (hooks.py `doctype_list_js`). The framework loads this after the ERP's own list script, so the
// the ERP indicators stay as they are: they still answer for every submitted PO.
(() => {
	const settings = (frappe.listview_settings["Purchase Order"] ||= {});
	const erpnext_indicator = settings.get_indicator;
	settings.add_fields = [...(settings.add_fields || []), "sent_to_supplier_on"];
	// The framework answers a draft with its own red "Draft" first, unless the list says it does it.
	settings.has_indicator_for_draft = true;
	settings.get_indicator = (doc) => {
		if (doc.docstatus === 0) {
			return doc.sent_to_supplier_on
				? [__("Sent"), "purple", "docstatus,=,0|sent_to_supplier_on,is,set"]
				: [__("Draft"), "red", "docstatus,=,0|sent_to_supplier_on,is,not set"];
		}
		return erpnext_indicator ? erpnext_indicator(doc) : undefined;
	};
})();
