// License: MIT
// The one door to the server for every Hub Core screen (docs/erp-app/frappe-ui-pages.md, "Getting data"): `call(method, args,
// options)` runs a whitelisted method and gives its answer (`message`). A read goes through `read` (store.js), which keeps
// the answer; a save goes through `act`, which clears the kept answers it changed. Both come here.
//
// How the call goes:
// - On a Desk page, through Desk's own `frappe.call`, so a refusal opens the framework's dialog, `freeze` and `btn` work, the
//   documents in the answer join Desk's model, and an ended session goes to the login, as for the framework's own screens.
// - On a website page, and for a `silent` call anywhere, through `fetch`. The website's `frappe.call` has no handler for
//   HTTP 400, 401 or 500, so such a call would never end, and Desk's opens a dialog for a refusal even when told to be
//   silent. A website call that is not `silent` opens the framework's "Message" dialog with the server's messages.
//
// `options`: `signal` (an AbortSignal: the call stops, and the promise rejects with the signal's reason), `silent` (no dialog
// at all: a refusal only rejects), `type` ("GET" for a method that only allows GET), and Desk's `btn`, `freeze` and
// `freeze_message`. A refusal rejects with a `CallError`: `answer` is the framework's answer (`exc_type`, `_server_messages`).

// The options handed on to Desk's `frappe.call`.
const DESK_OPTIONS = ["type", "btn", "freeze", "freeze_message"];

export class CallError extends Error {
	constructor(answer, status) {
		super(serverReason(answer) || `HTTP ${status ?? "error"}`);
		this.name = "CallError";
		this.answer = answer && typeof answer === "object" ? answer : {};
		this.status = status;
		this.exc_type = this.answer.exc_type;
	}
}

export function call(method, args = {}, options = {}) {
	const { signal } = options;
	if (signal?.aborted) return Promise.reject(signal.reason);

	const frappe = globalThis.frappe;
	const desk = typeof frappe?.request?.call === "function";
	return desk && !options.silent ? viaDesk(frappe, method, args, options) : viaFetch(frappe, method, args, options);
}

function viaDesk(frappe, method, args, options) {
	const { signal } = options;
	return new Promise((resolve, reject) => {
		const passed = Object.fromEntries(DESK_OPTIONS.filter((name) => options[name] !== undefined).map((name) => [name, options[name]]));
		const request = frappe.call({
			method,
			args,
			...passed,
			callback: (r) => resolve(r?.message),
			error: (r) => reject(signal?.aborted ? signal.reason : new CallError(r)),
		});

		// Desk calls `error` only for the refusals it knows; this ends the promise for the others (a dropped connection).
		request?.fail?.((xhr) => reject(signal?.aborted ? signal.reason : new CallError(xhr?.responseJSON, xhr?.status)));
		signal?.addEventListener(
			"abort",
			() => {
				request?.abort?.();
				reject(signal.reason);
			},
			{ once: true }
		);
	});
}

async function viaFetch(frappe, method, args, options) {
	const { signal, silent, btn } = options;
	const get = String(options.type || "POST").toUpperCase() === "GET";
	const query = get ? `?${new URLSearchParams(formValues(args))}` : "";
	const headers = { Accept: "application/json", "X-Frappe-CSRF-Token": frappe?.csrf_token || "" };
	if (!get) headers["Content-Type"] = "application/json";

	setDisabled(btn, true);
	try {
		const response = await globalThis.fetch(`/api/method/${method}${query}`, {
			method: get ? "GET" : "POST",
			headers,
			body: get ? undefined : JSON.stringify(args ?? {}),
			credentials: "same-origin",
			signal,
		});
		const answer = await response.json().catch(() => ({}));

		if (!silent) serverMessages(answer).forEach((message) => frappe?.msgprint?.(message));
		if (!response.ok) throw new CallError(answer, response.status);
		return answer.message;
	} finally {
		setDisabled(btn, false);
	}
}

// A GET sends its arguments in the address: an object or a list as JSON, as the framework's own call does.
function formValues(args) {
	const values = {};
	for (const [name, value] of Object.entries(args ?? {})) {
		if (value === undefined || value === null) continue;
		values[name] = typeof value === "object" ? JSON.stringify(value) : String(value);
	}

	return values;
}

// The button is a jQuery object or an element, as with Desk's `btn`.
function setDisabled(btn, disabled) {
	if (!btn) return;
	for (const element of btn.jquery ? btn.toArray() : [btn]) element.disabled = disabled;
}

// The framework puts the reasons of a call in `_server_messages`: a JSON list of JSON texts, each with a `message`. `answer` is the framework's
// answer, or the `CallError` a refused call rejected with.
export function serverMessages(answer) {
	const source = answer instanceof CallError ? answer.answer : answer;
	try {
		return JSON.parse(source?._server_messages || "[]").map((text) => (typeof text === "string" ? JSON.parse(text) : text));
	} catch {
		return [];
	}
}

// The server's reasons as one sentence, for a screen that says a refusal in place.
export function serverReason(answer) {
	return serverMessages(answer)
		.map((message) => (typeof message === "string" ? message : message?.message))
		.filter(Boolean)
		.join(" ");
}
