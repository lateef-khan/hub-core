// License: MIT
// "Customer at a glance": a strip on the Issue and Customer forms (hooks.py `doctype_js`) with who the customer is, the
// units they own and what each one's coverage says, and the work that is open. The data is one call,
// `hub_erp.service.customer_summary.get`, that a page for the customer can use too. The strip uses Desk's own
// classes and colors.
frappe.provide("hub_erp.service");

// One pill for parts or labor: green while covered (with the end date), orange once it ended, gray when never covered.
hub_erp.service.coverage_pill = function (unit, kind, label) {
	const until = unit[`${kind}_covered_until`];
	const date = until ? frappe.datetime.str_to_user(until) : "";
	if (unit[`${kind}_covered`]) return `<span class="indicator-pill green">${label} ${__("until")} ${date}</span>`;
	if (until) return `<span class="indicator-pill orange">${label} ${__("ended")} ${date}</span>`;
	return `<span class="indicator-pill gray">${label} ${__("not covered")}</span>`;
};

hub_erp.service.glance_link = function (doctype, name) {
	const text = frappe.utils.escape_html(name);
	return `<a href="${frappe.utils.get_form_link(doctype, name)}">${text}</a>`;
};

hub_erp.service.glance_contact = function (summary) {
	const customer = summary.customer;
	const lines = [customer.phone, customer.email, customer.address]
		.filter(Boolean)
		.map((line) => `<div>${frappe.utils.escape_html(line)}</div>`);
	return lines.length ? lines.join("") : `<div class="text-muted">${__("No phone, email or address on the customer.")}</div>`;
};

hub_erp.service.glance_units = function (summary, this_serial_no) {
	if (!summary.units.length) return `<div class="text-muted">${__("No units.")}</div>`;
	return summary.units
		.map((unit) => {
			const here = unit.serial_no === this_serial_no ? ` <span class="indicator-pill blue">${__("This case")}</span>` : "";
			const pills = [hub_erp.service.coverage_pill(unit, "parts", __("Parts")), hub_erp.service.coverage_pill(unit, "labor", __("Labor"))].join(" ");
			const product = frappe.utils.escape_html(unit.item_name || unit.item_code || "");
			return `<div class="mb-2"><div>${hub_erp.service.glance_link("Serial No", unit.serial_no)} <span class="text-muted">${product}</span>${here}</div><div>${pills}</div></div>`;
		})
		.join("");
};

hub_erp.service.glance_work = function (summary, this_issue) {
	const rows = summary.issues.map((issue) => {
		const here = issue.name === this_issue ? ` <span class="indicator-pill blue">${__("This case")}</span>` : "";
		const style = issue.open ? ' class="mb-1"' : ' class="mb-1 text-muted"';
		const subject = frappe.utils.escape_html(issue.subject || "");
		return `<div${style}>${hub_erp.service.glance_link("Issue", issue.name)} ${subject} <span class="text-muted">${frappe.utils.escape_html(__(issue.status))}</span>${here}</div>`;
	});
	const counts = [
		[__("Open claims"), summary.claims.length],
		[__("Open visits"), summary.visits.length],
		[__("Open returns"), summary.rmas.length],
	]
		.map(([label, count]) => `${label}: <b>${count}</b>`)
		.join(" &middot; ");
	return `${rows.join("") || `<div class="text-muted">${__("No cases.")}</div>`}<div class="mt-2 text-muted">${counts}</div>`;
};

// The strip as HTML. `current` names the case on the screen (`serial_no`, `issue`) so its unit and row say "This case".
hub_erp.service.glance_html = function (summary, current = {}) {
	const column = (title, body) => `<div><div class="text-muted small mb-1">${title}</div>${body}</div>`;
	const hidden = summary.hidden.length
		? `<div class="text-muted small mt-2">${__("Not shown, because your roles cannot read it")}: ${summary.hidden.map((doctype) => __(doctype)).join(", ")}.</div>`
		: "";
	return (
		`<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:var(--padding-lg);width:100%">` +
		column(__("Contact"), hub_erp.service.glance_contact(summary)) +
		column(__("Units"), hub_erp.service.glance_units(summary, current.serial_no)) +
		column(__("Cases"), hub_erp.service.glance_work(summary, current.issue)) +
		`</div>${hidden}`
	);
};

// Puts the strip on the form: in the form's dashboard when the form has no tabs (the Issue), and at the top of its first tab
// when it has them (the Customer), since a tabbed form keeps its dashboard in the Connections tab, out of sight.
hub_erp.service.place_glance = function (frm, html) {
	const title = __("Customer at a glance");
	frm.layout.wrapper.find(".hub-glance-holder").remove();
	const tabs = frm.layout.tabs || [];
	if (tabs.length < 2) return frm.dashboard.add_section(html, title, "hub-glance-holder");
	$(
		`<div class="form-section card-section visible-section hub-glance-holder"><div class="section-head">${title}</div><div class="section-body">${html}</div></div>`
	).prependTo(tabs[0].wrapper);
};

// Shows the strip for `customer`. A slow answer for a customer the form has since moved away from is dropped. A failed
// call shows nothing: the form works without it.
hub_erp.service.show_glance = function (frm, customer, current) {
	if (!customer || frm.is_new()) return Promise.resolve();
	return frappe
		.xcall("hub_erp.service.customer_summary.get", { customer })
		.then((summary) => {
			const still_here = frm.doctype === "Customer" ? frm.doc.name === customer : frm.doc.customer === customer;
			if (!still_here) return;
			hub_erp.service.place_glance(frm, hub_erp.service.glance_html(summary, current));
			return summary;
		})
		.catch(() => {});
};
