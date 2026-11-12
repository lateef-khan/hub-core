// License: MIT
// What the website page gives the app (shared/host.js): the signed-in person and what the page's Python wrote into the
// page (`field-service-boot`), and calls through `fetch` with the page's CSRF token, read as the call goes out (Frappe writes it
// into the page after the page's own scripts). Frappe's website `frappe.call` has no handler for HTTP 400, 401 or 500, so a refused
// call would never end; `fetch` rejects every answer that is not OK, with Frappe's answer (`exc_type`, `_server_messages`).

// A technician's calls are `phone_visit`'s; a contractor user's are `contractors/portal.py`'s, under the same names where the
// screen is the same (`my_visits`, `done_visits`, `get_visit`).
const VISIT_API = "hub_erp.service.phone_visit";
const CONTRACTOR_API = "hub_erp.service.contractors.portal";

// `bootId` is the id of the page's boot element: another website page that has no Field Service boot names its own (contractor_money).
export function pageOptions(root = document, frappe = window.frappe, fetcher = (...args) => window.fetch(...args), bootId = "field-service-boot") {
	const boot = JSON.parse(root.getElementById(bootId).textContent);
	const api = boot.is_contractor ? CONTRACTOR_API : VISIT_API;
	// `options.silent` is for a screen that says a refusal's sentence in place: the call must not open Frappe's own "Message" dialog
	// with the same sentence. Every other refused call opens the dialog, as Frappe's `frappe.call` does, so the person reads the
	// server's reason.
	const request = async (method, args, options = {}) => {
		const response = await fetcher(`/api/method/${method}`, {
			method: "POST",
			body: JSON.stringify(args ?? {}),
			headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, Accept: "application/json", "Content-Type": "application/json" },
		});
		const answer = await response.json().catch(() => ({}));
		if (!response.ok) {
			if (!options.silent) serverMessages(answer).forEach((message) => frappe.msgprint(message));
			throw answer;
		}
		return answer.message;
	};

	return {
		boot,
		user: boot.user,
		// A whitelisted call of any app (the apps list, the theme, log out). `options` may be `{ silent: true }`.
		request,
		// A call of the visit API, by its short name.
		call: (method, args) => request(`${api}.${method}`, args),
		// A call that posts one file as the form field `file`, with `args` as the other fields. Frappe's own upload call needs write on
		// the document, which a contractor user has not, so a photo goes to the contractor API's own call. Throws the server's reason.
		upload: async (method, file, args = {}) => {
			const body = new FormData();
			body.append("file", file, file.name);
			Object.entries(args).forEach(([key, value]) => body.append(key, value));
			const response = await fetcher(`/api/method/${api}.${method}`, {
				method: "POST",
				body,
				headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, Accept: "application/json" },
			});
			const answer = await response.json().catch(() => ({}));
			if (!response.ok) throw new Error(serverReason(answer) || response.statusText);
			return answer.message;
		},
	};
}

// Frappe puts the reasons of a refused call in `_server_messages`: a JSON list of JSON texts, each with a `message`.
function serverMessages(answer) {
	try {
		return JSON.parse(answer._server_messages || "[]").map((text) => JSON.parse(text));
	} catch {
		return [];
	}
}

export function serverReason(answer) {
	return serverMessages(answer)
		.map((message) => message.message)
		.filter(Boolean)
		.join(" ");
}
