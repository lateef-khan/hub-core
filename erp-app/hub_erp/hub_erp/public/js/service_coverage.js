// License: MIT
// What the coverage of a unit says, drawn the same way on the Issue, the Warranty Claim and the Warranty Coverage forms
// (hooks.py `doctype_js`) and in the Register dialog. The server gives the view (`hub_erp.service.coverage.view`), the one
// rule every screen asks; these draw it with Frappe's own indicator, table and alert styles.
frappe.provide("hub_erp.service");

const COVERAGE_STATUS = {
	covered: { colour: "green", text: () => __("Covered") },
	partly: { colour: "orange", text: (view) => __("Partly covered: {0} of {1} parts", [view.covered, view.total]) },
	none: { colour: "red", text: () => __("Not covered") },
};

// One short line: the colour is only on the indicator's dot, so the words stay easy to read.
hub_erp.service.coverage_status_html = function (view) {
	const status = COVERAGE_STATUS[view.status] || COVERAGE_STATUS.none;
	return `<div class="hub-coverage-status"><span class="indicator ${status.colour}">${frappe.utils.escape_html(status.text(view))}</span></div>`;
};

// A row per component, the covered ones first (the server's order). An ended row is grey.
hub_erp.service.coverage_table_html = function (rows) {
	if (!rows.length) return "";
	const body = rows
		.map((row) => {
			const until = row.lifetime ? __("Lifetime") : row.covered_until ? frappe.datetime.str_to_user(row.covered_until) : "";
			return (
				`<tr${row.covered ? "" : ' class="text-muted"'}>` +
				`<td>${frappe.utils.escape_html(row.component)}</td><td>${until}</td><td>${row.covered ? __("Covered") : __("Ended")}</td></tr>`
			);
		})
		.join("");
	const head = [__("Component"), __("Covered until"), __("Status")].map((label) => `<th>${label}</th>`).join("");
	return `<table class="table table-sm table-bordered hub-coverage-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
};

// The status line, then the table; `collapsed` puts the table under "See parts", for a banner that must stay short.
hub_erp.service.coverage_view_html = function (view, { collapsed = false } = {}) {
	const table = hub_erp.service.coverage_table_html(view.rows || []);
	const shown = collapsed && table ? `<details class="hub-coverage-parts"><summary>${__("See parts")}</summary>${table}</details>` : table;
	return `<div class="hub-coverage">${hub_erp.service.coverage_status_html(view)}${shown}</div>`;
};

// Facts about the unit as label and value lines (`facts`: {label, value}), and each warning in its own yellow alert.
hub_erp.service.unit_facts_html = function ({ facts = [], warnings = [] } = {}) {
	const esc = frappe.utils.escape_html;
	const lines = facts
		.map((fact) => `<div class="hub-unit-fact"><span class="text-muted">${esc(fact.label)}</span> ${esc(fact.value)}</div>`)
		.join("");
	const alerts = warnings.map((warning) => `<div class="alert alert-warning hub-unit-warning">${esc(warning)}</div>`).join("");
	return lines || alerts ? `<div class="hub-unit-facts">${lines}${alerts}</div>` : "";
};

// Asks for the coverage of the form's Serial No on `date` and draws it in the form's intro, on a plain background: the
// status line carries the colour. Returns the answer, or nothing when the form has no Serial No.
hub_erp.service.show_coverage = function (frm, date, { collapsed = false } = {}) {
	frm.set_intro("");
	if (!frm.doc.serial_no) return Promise.resolve();
	const serial_no = frm.doc.serial_no;
	return frappe.xcall("hub_erp.service.claims.coverage_of", { serial_no, on_date: date }).then((answer) => {
		// A slow answer for a Serial No that has since been changed is dropped.
		if (frm.doc.serial_no !== serial_no) return;
		frm.set_intro(hub_erp.service.coverage_view_html(answer.view, { collapsed }), "white");
		return answer;
	});
};
