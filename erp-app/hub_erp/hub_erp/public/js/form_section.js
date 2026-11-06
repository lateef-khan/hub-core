// License: MIT
// Puts a section on a form (hooks.py `doctype_js`): in the form's dashboard when the form has no tabs (the Issue), and at the top of
// its first tab when it has them (the Sales Order), since a tabbed form keeps its dashboard in the Connections tab,
// out of sight. `holder` is the section's CSS class: a section of that class that is already on the form is replaced. `title` may be
// empty, for a section with no head. `first` puts a dashboard section above the others (a tab's section always goes to its top).
// `above_tabs` puts the section at the top of the form, above its tabs, so it shows on every tab.
// A tab's or the form's section is built as Desk builds a section of a form (head, body, one full-width column, one control), so Desk's own CSS
// spaces its sides and its foot; a section in a tab with no form control in it is hidden by Desk (`refresh_sections`), hence the control.
// Its `<form>` never submits: a `<button>` with no type in the content would submit it and reload the Desk page.
frappe.provide("hub_erp.service");

hub_erp.service.place_section = function (frm, holder, title, html, { first = false, above_tabs = false } = {}) {
	frm.layout.wrapper.find(`.${holder}`).remove();

	const tabs = frm.layout.tabs || [];
	if (!above_tabs && tabs.length < 2) {
		const body = frm.dashboard.add_section(html, title, holder);

		if (first) body.closest(".form-dashboard-section").prependTo(frm.dashboard.parent);

		return body;
	}

	const head = title ? `<div class="section-head">${title}</div>` : "";
	$(
		`<div class="form-section card-section visible-section ${holder}">${head}` +
			`<div class="section-body"><div class="form-column col-sm-12"><form><div class="frappe-control form-group">${html}</div></form></div></div></div>`
	)
		.on("submit", false)
		.prependTo(above_tabs ? frm.layout.wrapper : tabs[0].wrapper);
};
