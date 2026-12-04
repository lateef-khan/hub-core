// License: MIT
// The Job Events page: the job runs of this site, read in the browser from the day files in the bucket and the runs not shipped
// yet (docs/erp-app/job-events-reading.md). It is a framework UI kit app (frontend/src/pages/job_events/, built into
// public/frontend/job_events/ by `bench build`). Who may open it, and so call its API, is the page's role list: System Manager,
// and any role a company adds in Role Permission for Page and Report. A user without it gets the framework's own
// "not permitted" screen: from the page loader, or from the app when the role is taken away while the page is open.

const JOB_EVENTS_PAGE = "job-events";
const JOB_EVENTS_API = "hub_erp.job_events.api.";
const JOB_EVENTS_BUNDLE = "/assets/hub_erp/frontend/job_events/";

frappe.pages[JOB_EVENTS_PAGE].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Job Events"),
		single_column: true,
	});
	const host = document.createElement("div");
	page.main[0].append(host);

	return frappe.require([`${JOB_EVENTS_BUNDLE}job_events.css`, `${JOB_EVENTS_BUNDLE}job_events.js`]).then(() => {
		wrapper.job_events = hub_erp.job_events.mount(host, {
			// The app says a refusal in place, or hands it to `notPermitted`, so Desk opens no dialog for it.
			call: (method, args) => hub_erp.data.call(`${JOB_EVENTS_API}${method}`, args, { silent: true }),
			notPermitted: () => {
				wrapper.job_events?.destroy();
				wrapper.job_events = null;
				frappe.show_not_permitted(JOB_EVENTS_PAGE);
			},
			openErrorLog: (job, from, to) =>
				frappe.set_route("List", "Error Log", { method: job, creation: ["Between", [system_time(from), system_time(to)]] }),
			site: frappe.boot.sitename,
			// The Items card's views are kept in the browser per site and user (frontend/src/pages/job_events/lib/views.js).
			user: frappe.session.user,
			assets: `${JOB_EVENTS_BUNDLE}duckdb/`,
			opfs: () => navigator.storage.getDirectory(),
		});
		wrapper.job_events.show(frappe.get_route().slice(1));
	});
};

frappe.pages[JOB_EVENTS_PAGE].on_page_show = function (wrapper) {
	wrapper.job_events?.show(frappe.get_route().slice(1));
};

// A moment (milliseconds) as the site's own time, the time an Error Log's `creation` is kept in.
function system_time(ms) {
	const zone = frappe.boot.time_zone?.system;
	const at = zone && moment.tz ? moment(ms).tz(zone) : moment(ms);
	return at.format("YYYY-MM-DD HH:mm:ss");
}
