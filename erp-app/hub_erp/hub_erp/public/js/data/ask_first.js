// License: MIT
// The ask-first point (docs/company-hooks.md, "Ask first"): a company app names, in `hub_erp_ask_first`, questions a person
// answers before a Hub Core action runs, such as who picked the orders when packers share one login. The Desk's boot holds
// them (`frappe.boot.hub_erp_ask_first`: action name -> Frappe dialog fields).
//
// `askFirst(action, method, args, options)` runs the action as `act(method, args, options)` does. When the action has
// questions it first shows them in one box; the answers go with the call as `args.answers` ({fieldname: value}), and the
// server checks them again. Closing the box runs nothing: the promise ends with `undefined`. `options` is what `act` takes,
// plus `title`, the box's title and button (the action's label).
//
// A field's `options_method` is a whitelisted method of the company app, read (store.js) with `{ action }` when the box opens:
// for a Select it gives the options (a text, or `{ value, label }`), for a Link the filters of its list.
import { act, read } from "./store.js";

// The key of the option lists: the company's method may read any DocType, so none is named.
const OPTIONS_KEY = "hub:ask-first";

export async function askFirst(action, method, args = {}, { title, ...options } = {}) {
	const questions = globalThis.frappe?.boot?.hub_erp_ask_first?.[action] || [];
	if (!questions.length) return act(method, args, options);

	const fields = await Promise.all(questions.map((question) => boxField(action, question)));
	const answers = await ask(title || action, fields);
	if (answers === undefined) return undefined;

	return act(method, { ...args, answers }, options);
}

async function boxField(action, { options_method, ...field }) {
	if (!options_method) return field;

	const given = await read(OPTIONS_KEY, options_method, { action });
	if (field.fieldtype === "Link") return { ...field, get_query: () => ({ filters: given || {} }) };

	// A blank first option, so a required Select starts unanswered rather than on the first name.
	return { ...field, options: [{ value: "", label: "" }, ...(given || []).map(asOption)] };
}

function asOption(option) {
	return typeof option === "object" ? option : { value: option, label: option };
}

// The answers, or `undefined` when the box is closed.
function ask(title, fields) {
	const frappe = globalThis.frappe;
	return new Promise((resolve) => {
		let answered = false;
		const dialog = new frappe.ui.Dialog({
			title: __(title),
			fields,
			primary_action_label: __(title),
			primary_action: (values) => {
				const missing = fields.filter((field) => field.reqd && !String(values?.[field.fieldname] ?? "").trim());
				if (missing.length) {
					frappe.msgprint?.(__("Answer {0}.", [missing.map((field) => __(field.label || field.fieldname)).join(", ")]));
					return;
				}

				answered = true;
				dialog.hide();
				resolve(values);
			},
		});

		dialog.onhide = () => {
			if (!answered) resolve(undefined);
		};
		dialog.show();
	});
}
