// License: MIT
// What the website page gives the app (shared/host.js): the signed-in person and the branding the page's Python wrote into the
// page (`field-service-boot`), and calls through Frappe's own `frappe.xcall`, which sends the page's CSRF token.

const API = "hub_erp.service.phone_visit";

export function pageOptions(root = document, frappe = window.frappe) {
	const boot = JSON.parse(root.getElementById("field-service-boot").textContent);
	const request = (method, args) => frappe.xcall(method, args);
	return {
		boot,
		user: boot.user,
		// A whitelisted call of any app (the apps list, the theme, log out).
		request,
		// A call of the visit API (hub_erp/service/phone_visit.py), by its short name.
		call: (method, args) => request(`${API}.${method}`, args),
	};
}
