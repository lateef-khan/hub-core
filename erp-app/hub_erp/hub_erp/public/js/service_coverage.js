// License: MIT
// What the coverage of a unit says, drawn the same way on the Issue, the Warranty Claim and the Warranty Coverage forms
// (hooks.py `doctype_js`) and in the Register dialog. The server gives the view (`hub_erp.service.coverage.view`), the one
// rule every screen asks; these draw its status line with the framework's own indicator, and its components as a framework UI kit list.
frappe.provide("hub_erp.service");

const COVERAGE_STATUS = {
	covered: { colour: "green", text: () => __("Covered") },
	partly: { colour: "orange", text: (view) => __("Partly covered: {0} of {1} components", [view.covered, view.total]) },
	none: { colour: "red", text: () => __("Not covered") },
};

// One short line: the colour is only on the indicator's dot, so the words stay easy to read.
hub_erp.service.coverage_status_html = function (view) {
	const status = COVERAGE_STATUS[view.status] || COVERAGE_STATUS.none;
	return `<div class="hub-coverage-status"><span class="indicator ${status.colour}">${frappe.utils.escape_html(status.text(view))}</span></div>`;
};

// The status line, then the place of the list of components, which `mount_coverage_list` fills; `collapsed` puts the list
// under "See components", for a banner that must stay short.
hub_erp.service.coverage_view_html = function (view, { collapsed = false } = {}) {
	const list = (view.rows || []).length ? '<div class="hub-coverage-list"></div>' : "";
	const shown = collapsed && list ? `<details class="hub-coverage-parts"><summary>${__("See components")}</summary>${list}</details>` : list;
	return `<div class="hub-coverage">${hub_erp.service.coverage_status_html(view)}${shown}</div>`;
};

const COVERAGE_LIST = "/assets/hub_erp/frontend/coverage_list/";

// Draws the rows of `view` as a framework UI kit list (frontend/src/pages/coverage_list/, built into public/frontend/coverage_list/ by
// `bench build`) in the place `coverage_view_html` left in `container`. `owner`, the form or the dialog, keeps the list it
// drew last, and that one is taken down first. Each call takes a new draw number; when the app has loaded, only the owner's
// latest draw is mounted, and only while its place is still in the page.
hub_erp.service.mount_coverage_list = function (owner, container, view) {
	const draw = (owner.hub_coverage_draw || 0) + 1;
	owner.hub_coverage_draw = draw;
	hub_erp.service.drop_coverage_list(owner);
	const host = container.querySelector(".hub-coverage-list");
	if (!host) return Promise.resolve();
	return frappe.require([`${COVERAGE_LIST}coverage_list.css`, `${COVERAGE_LIST}coverage_list.js`]).then(() => {
		if (owner.hub_coverage_draw !== draw || !host.isConnected) return;
		hub_erp.service.drop_coverage_list(owner);
		owner.hub_coverage_list = hub_erp.coverage_list.mount(host, view.rows, {
			formatDate: (iso) => frappe.datetime.str_to_user(iso),
			formatNumber: (number) => format_number(number, null, 0),
		});
	});
};

// Takes down the list `owner` drew last, when its place is cleared.
hub_erp.service.drop_coverage_list = function (owner) {
	owner.hub_coverage_list?.destroy();
	owner.hub_coverage_list = null;
};

const COVERAGE_HOLDER = "hub-coverage-holder";

// The view as the first section of the form, in the form's own column like the sections under it (an intro would run the full
// width of the page): the status line carries the colour.
hub_erp.service.show_coverage_view = function (frm, view, { collapsed = false } = {}) {
	hub_erp.service.place_section(frm, COVERAGE_HOLDER, "", hub_erp.service.coverage_view_html(view, { collapsed }), { first: true });

	return hub_erp.service.mount_coverage_list(frm, frm.wrapper, view);
};

// Takes the view of `frm` down: its section and its list.
hub_erp.service.clear_coverage = function (frm) {
	frm.layout.wrapper.find(`.${COVERAGE_HOLDER}`).remove();

	hub_erp.service.drop_coverage_list(frm);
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

// Asks for the coverage of the form's Serial No on `date` and draws it as a section of the form. Returns the answer, or nothing
// when the form has no Serial No.
hub_erp.service.show_coverage = function (frm, date, { collapsed = false } = {}) {
	hub_erp.service.clear_coverage(frm);
	if (!frm.doc.serial_no) return Promise.resolve();
	const serial_no = frm.doc.serial_no;
	return hub_erp.data.read("Serial No", "hub_erp.service.claims.coverage_of", { serial_no, on_date: date }).then((answer) => {
		// A slow answer for a Serial No that has since been changed is dropped.
		if (frm.doc.serial_no !== serial_no) return;
		hub_erp.service.show_coverage_view(frm, answer.view, { collapsed });
		return answer;
	});
};
