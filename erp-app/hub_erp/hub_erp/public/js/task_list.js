// License: MIT
// The title of a Task, in the list and on the form (hooks.py `doctype_list_js`): its real status, as ERPNext shows
// it. The review Workflow's state ("Proposed") shows only while a draft still waits for a person. Frappe loads this
// after ERPNext's own list script and wraps its indicator.
(() => {
	const settings = (frappe.listview_settings["Task"] ||= {});
	const erpnext_indicator = settings.get_indicator;
	settings.add_fields = [...(settings.add_fields || []), "status", "workflow_state"];
	settings.get_indicator = (doc) => {
		if (doc.workflow_state === "Proposed" && doc.status === "Open") {
			return [__("Proposed"), "orange", "workflow_state,=,Proposed|status,=,Open"];
		}
		const erpnext = erpnext_indicator && erpnext_indicator(doc);
		if (erpnext) return erpnext;
		return [__(doc.status), frappe.utils.guess_colour(doc.status), "status,=," + doc.status];
	};
})();
