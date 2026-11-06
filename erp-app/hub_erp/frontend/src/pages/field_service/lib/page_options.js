// License: MIT
// What the website page gives the app (shared/host.js): the signed-in person and the branding the page's Python wrote into the
// page (`field-service-boot`), and calls through Frappe's own `frappe.call`, which sends the page's CSRF token. A refused call is
// rejected with Frappe's answer (`exc_type`, `_server_messages`); `frappe.xcall` keeps only its `message`, which a refusal has not.

// A technician's calls are `phone_visit`'s; a contractor user's are `contractors/portal.py`'s, under the same names where the
// screen is the same (`my_visits`, `done_visits`, `get_visit`).
const VISIT_API = "hub_erp.service.phone_visit";
const CONTRACTOR_API = "hub_erp.service.contractors.portal";

export function pageOptions(root = document, frappe = window.frappe, fetcher = (...args) => window.fetch(...args)) {
	const boot = JSON.parse(root.getElementById("field-service-boot").textContent);
	const api = boot.is_contractor ? CONTRACTOR_API : VISIT_API;
	// `options.silent` is for a screen that says a refusal's sentence in place: the call must not open Frappe's own "Message" dialog
	// with the same sentence. The website's `frappe.call` has no such option (it shows every server message with `frappe.msgprint`
	// unless `error_msg` is set), so a silent call goes through `fetch`, like `upload`, and is rejected with the server's answer.
	// Every other call keeps Frappe's dialog, so the person reads the server's reason.
	const silentRequest = async (method, args) => {
		const response = await fetcher(`/api/method/${method}`, {
			method: "POST",
			body: JSON.stringify(args ?? {}),
			headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, Accept: "application/json", "Content-Type": "application/json" },
		});
		const answer = await response.json().catch(() => ({}));
		if (!response.ok) throw answer;
		return answer.message;
	};
	const request = (method, args, options = {}) =>
		options.silent
			? silentRequest(method, args)
			: new Promise((resolve, reject) => {
					frappe.call({ method, args, type: "POST", ...options, callback: (answer) => resolve(answer.message), error: reject });
				});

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
export function serverReason(answer) {
	try {
		return JSON.parse(answer._server_messages || "[]")
			.map((text) => JSON.parse(text).message)
			.filter(Boolean)
			.join(" ");
	} catch {
		return "";
	}
}
