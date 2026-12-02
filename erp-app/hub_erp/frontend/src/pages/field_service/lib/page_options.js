// License: MIT
// What the website page gives the app (shared/host.js): the signed-in person and what the page's Python wrote into the
// page (`field-service-boot`), and its calls, which go through the one door to the server (hub_erp/public/js/data/call.js):
// on a website page that is `fetch` with the page's CSRF token, read as the call goes out (the framework writes it into the page after
// the page's own scripts). A refused call rejects with a `CallError` that holds the framework's answer (`exc_type`, `_server_messages`).
import { call as callServer, serverReason } from "../../../../../hub_erp/public/js/data/call.js";

export { serverReason };

// A technician's calls are `phone_visit`'s; a contractor user's are `contractors/portal.py`'s, under the same names where the
// screen is the same (`my_visits`, `done_visits`, `get_visit`).
const VISIT_API = "hub_erp.service.phone_visit";
const CONTRACTOR_API = "hub_erp.service.contractors.portal";

// `bootId` is the id of the page's boot element: another website page that has no Field Service boot names its own (contractor_money).
export function pageOptions(root = document, bootId = "field-service-boot") {
	const boot = JSON.parse(root.getElementById(bootId).textContent);
	const api = boot.is_contractor ? CONTRACTOR_API : VISIT_API;
	// `options.silent` is for a screen that says a refusal's sentence in place: the call must not open the framework's own "Message" dialog
	// with the same sentence. Every other refused call opens the dialog, as the framework's `frappe.call` does, so the person reads the
	// server's reason.
	const request = (method, args, options = {}) => callServer(method, args ?? {}, { silent: !!options.silent });

	return {
		boot,
		user: boot.user,
		// A whitelisted call of any app (the apps list, the theme, log out). `options` may be `{ silent: true }`.
		request,
		// A call of the visit API, by its short name.
		call: (method, args) => request(`${api}.${method}`, args),
		// A call that posts one file as the form field `file`, with `args` as the other fields. The framework's own upload call needs write on
		// the document, which a contractor user has not, so a photo goes to the contractor API's own call. Throws the server's reason.
		upload: async (method, file, args = {}) => {
			const body = new FormData();
			body.append("file", file, file.name);
			Object.entries(args).forEach(([key, value]) => body.append(key, value));
			// data-call-ok: a file goes up as a form, which the one door (JSON) does not send
			const response = await window.fetch(`/api/method/${api}.${method}`, {
				method: "POST",
				body,
				headers: { "X-Frappe-CSRF-Token": window.frappe?.csrf_token || "", Accept: "application/json" },
			});
			const answer = await response.json().catch(() => ({}));
			if (!response.ok) throw new Error(serverReason(answer) || response.statusText);
			return answer.message;
		},
	};
}
