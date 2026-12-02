// License: MIT
// The Address web form (`/address`, the ERP's web form "addresses"): its State box is the drop-down of state_select.js, on the form's
// country (docs/erp-app/state-province.md). Loaded by `webform_include_js` (hooks.py) inside the web form's own script, which framework renders
// as a Jinja template, so this file has no Jinja braces. The framework version 16's web form script makes the form in `frappe.ready`, and this
// script's `frappe.ready` runs after it.
frappe.ready(() => {
	const fields = frappe.web_form?.fields_dict;
	if (fields) hub_erp.state_select.box(fields.state, fields.country);
});
