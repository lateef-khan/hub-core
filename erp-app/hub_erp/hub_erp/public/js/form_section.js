// License: MIT
// Puts a section on a form (hooks.py `doctype_js`): in the form's dashboard when the form has no tabs (the Issue), and at the top of
// its first tab when it has them (the Customer, the Sales Order), since a tabbed form keeps its dashboard in the Connections tab,
// out of sight. `holder` is the section's CSS class: a section of that class that is already on the form is replaced. A section
// in a tab with no form control in it is hidden by Desk (`refresh_sections`), so the body is marked as a control.
frappe.provide("hub_erp.service");

hub_erp.service.place_section = function (frm, holder, title, html) {
	frm.layout.wrapper.find(`.${holder}`).remove();
	const tabs = frm.layout.tabs || [];
	if (tabs.length < 2) return frm.dashboard.add_section(html, title, holder);
	$(
		`<div class="form-section card-section visible-section ${holder}"><div class="section-head">${title}</div><div class="section-body frappe-control">${html}</div></div>`
	).prependTo(tabs[0].wrapper);
};
