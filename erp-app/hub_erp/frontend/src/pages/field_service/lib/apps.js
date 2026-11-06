// License: MIT
// The "Apps" submenu of the user menu, as Frappe Helpdesk and CRM have it: the staff screen first, then the other apps of
// `frappe.apps.get_apps` (hub_erp's override gives the branded list). The staff screen is not listed twice: hub_erp's list names
// ERPNext's own entry the same as the first row.

// `desk` is `{title, logo, route}` of the first row, from the page. `apps` is what `get_apps` returned.
export function appRows(desk, apps) {
	const others = (apps || []).filter((app) => app.title !== desk.title);
	return [desk, ...others].map((app) => ({ title: app.title, logo: app.logo, route: app.route }));
}
