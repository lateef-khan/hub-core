// License: MIT
// The Case path bar (hooks.py `doctype_js`): on the Issue, Warranty Claim, Sales Order, Delivery Note and visit Task forms, the
// steps of the case, Case, Claim, Order, Shipped and Visit, each a link to its record, and the step to do next. The steps come from
// `hub_erp.service.case_path.case_path`. A record that is in no claim's chain shows no bar.
frappe.provide("hub_erp.service");

// The words of the bar. A function, so the language is read when the bar is drawn.
hub_erp.service.case_path_labels = () => ({
	case: __("Case"),
	claim: __("Claim"),
	order: __("Order"),
	shipped: __("Shipped"),
	visit: __("Visit"),
});

hub_erp.service.case_path_actions = () => ({
	make_order: __("Make Sales Order"),
	submit_order: __("Submit the order"),
	submit_quotation: __("Submit the Quotation"),
	order_quotation: __("Make Sales Order from the Quotation"),
	ship: __("Ship items"),
	book_visit: __("Book visit"),
	finish_visit: __("Finish visit"),
});

const CHEVRON = "polygon(0 0, calc(100% - 14px) 0, 100% 50%, calc(100% - 14px) 100%, 0 100%, 14px 50%)";
const STEP_COLORS = {
	done: "background:var(--green-100);color:var(--green-800)",
	next: "background:var(--gray-900);color:var(--white)",
	todo: "background:var(--gray-100);color:var(--text-muted)",
	optional: "background:var(--gray-100);color:var(--text-muted)",
	hidden: "background:var(--gray-100);color:var(--text-muted)",
};

// The Claim step of an Issue with more than one claim that is not Cancelled says which try the bar follows ("Claim 2 of 2"). When
// that claim has an earlier try, it also links to the Issue's claims. With one try the server sends no numbers and the step is as
// it always was.
hub_erp.service.case_path_tries = function (step, path) {
	if (step.key !== "claim" || !(path.claim_count > 1)) return { label: "", link: "" };
	const label = __("Claim {0} of {1}", [path.claim_position, path.claim_count]);
	if (!(path.claim_position > 1)) return { label, link: "" };

	const issue = encodeURIComponent(path.issue || "");
	return {
		label,
		link: `<a href="/desk/warranty-claim?issue=${issue}" style="color:inherit;text-decoration:underline">${__("earlier tries")}</a>`,
	};
};

// One step: its name (with a tick when done and "this" for the record on the screen), then its record, or what to do.
hub_erp.service.case_path_step = function (step, path = {}) {
	const labels = hub_erp.service.case_path_labels();
	const actions = hub_erp.service.case_path_actions();
	const tries = hub_erp.service.case_path_tries(step, path);
	const link = step.name
		? `<a href="${frappe.utils.get_form_link(step.doctype, step.name)}" style="color:inherit;text-decoration:underline">${frappe.utils.escape_html(step.name)}</a>`
		: "";
	const action = step.state === "next" && actions[step.action] ? `${actions[step.action]} &rarr;` : "";
	const note = { optional: __("if needed"), hidden: __("not shown to your role") }[step.state] || "";
	const tick = step.state === "done" ? "&check; " : "";
	const here = step.this ? ` (${__("this")})` : "";
	return (
		`<div class="hub-case-step" data-step="${step.key}" data-state="${step.state}" style="${STEP_COLORS[step.state]};clip-path:${CHEVRON};flex:1;min-width:130px;padding:var(--padding-sm) 22px">` +
		`<div><b>${tick}${tries.label || labels[step.key]}${here}</b></div>` +
		`<div class="small">${[link, tries.link, action || note].filter(Boolean).join(" ") || "&nbsp;"}</div></div>`
	);
};

hub_erp.service.case_path_html = function (path) {
	return `<div style="display:flex;gap:2px;width:100%;flex-wrap:wrap">${path.steps.map((step) => hub_erp.service.case_path_step(step, path)).join("")}</div>`;
};

// Shows the bar for the record on the form, and returns the path, or nothing when the record is in no claim's chain. A slow answer
// for a record the form has since moved away from is dropped. A failed call shows nothing: the form works without it.
hub_erp.service.show_case_path = function (frm) {
	frm.layout.wrapper.find(".hub-case-path-holder").remove();
	if (frm.is_new()) return Promise.resolve();
	const name = frm.doc.name;
	return hub_erp.data
		.read(frm.doctype, "hub_erp.service.case_path.case_path", { doctype: frm.doctype, name })
		.then((path) => {
			if (!path || frm.doc.name !== name) return;
			hub_erp.service.place_section(frm, "hub-case-path-holder", __("Case path"), hub_erp.service.case_path_html(path));
			return path;
		})
		.catch(() => {});
};
