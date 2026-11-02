// License: MIT
// The coverage pill of a component (hooks.py `doctype_js`), used by the serial picker of the Issue form.
frappe.provide("hub_erp.service");

// One pill for a row of a unit's `components`: green while covered (with the end date, or lifetime), orange once it ended,
// gray when never covered.
hub_erp.service.coverage_pill = function (row) {
	const name = frappe.utils.escape_html(row.component);
	const date = row.covered_until ? frappe.datetime.str_to_user(row.covered_until) : "";
	if (row.covered && row.lifetime) return `<span class="indicator-pill green">${name}: ${__("lifetime")}</span>`;
	if (row.covered) return `<span class="indicator-pill green">${name} ${__("until")} ${date}</span>`;
	if (row.covered_until) return `<span class="indicator-pill orange">${name} ${__("ended")} ${date}</span>`;
	return `<span class="indicator-pill gray">${name} ${__("not covered")}</span>`;
};
