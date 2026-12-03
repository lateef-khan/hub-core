// License: MIT
// The Job Events page: an empty shell for now. It will read the job spans through hub_erp.job_events.api
// (docs/erp-app/job-events-reading.md). Who may open it, and so call that API, is the page's role list: System
// Manager, and any role a company adds in Role Permission for Page and Report.

frappe.pages["job-events"].on_page_load = function (wrapper) {
	frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Job Events"),
		single_column: true,
	});
};
