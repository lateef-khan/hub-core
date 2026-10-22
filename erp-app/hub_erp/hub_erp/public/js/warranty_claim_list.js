// License: MIT
// The title of a Warranty Claim, in the list and on the form (hooks.py `doctype_list_js`): its real status. The
// review Workflow's state ("Proposed") shows only while a draft still waits for a person, so a claim that a visit
// closed never reads "Proposed". Frappe loads this after ERPNext's own list script and wraps what it finds.
(() => {
	const settings = (frappe.listview_settings["Warranty Claim"] ||= {});
	const erpnext_indicator = settings.get_indicator;
	const colors = { Open: "orange", "Work In Progress": "blue", Closed: "green", Cancelled: "red" };
	settings.add_fields = [...(settings.add_fields || []), "status", "workflow_state"];
	settings.get_indicator = (doc) => {
		if (doc.workflow_state === "Proposed" && doc.status === "Open") {
			return [__("Proposed"), "orange", "workflow_state,=,Proposed|status,=,Open"];
		}
		const erpnext = erpnext_indicator && erpnext_indicator(doc);
		if (erpnext) return erpnext;
		return [__(doc.status), colors[doc.status] || frappe.utils.guess_colour(doc.status), "status,=," + doc.status];
	};
})();
