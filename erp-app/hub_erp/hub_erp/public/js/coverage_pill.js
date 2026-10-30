// License: MIT
// The coverage pill of a unit (hooks.py `doctype_js`), used by the serial picker of the Issue form.
frappe.provide("hub_erp.service");

// One pill for parts or labor: green while covered (with the end date), orange once it ended, gray when never covered.
hub_erp.service.coverage_pill = function (unit, kind, label) {
	const until = unit[`${kind}_covered_until`];
	const date = until ? frappe.datetime.str_to_user(until) : "";
	if (unit[`${kind}_covered`]) return `<span class="indicator-pill green">${label} ${__("until")} ${date}</span>`;
	if (until) return `<span class="indicator-pill orange">${label} ${__("ended")} ${date}</span>`;
	return `<span class="indicator-pill gray">${label} ${__("not covered")}</span>`;
};
