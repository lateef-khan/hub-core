// Runs one of the classic Desk scripts of public/js/ (or several, in the order given, as `doctype_js` loads them) as the
// browser does, against a small fake of the framework, so a test reads the file that ships. `form_handlers[doctype]` holds what the script registered with `frappe.ui.form.on`.
// The scripts ask the server through `hub_erp.data` (data/): here `call`, `read`, `act` and `askFirst` all go to
// `overrides.server(method, args)`, a fake of the server that a test gives (or a `vi.fn()`), and `act` also records its options
// (`hub_erp.data.act.mock`). `askFirst` asks nothing: a test of a closed box replaces it.
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import { vi } from "vitest";

const JS_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export function runDeskScript(names, overrides = {}) {
	const form_handlers = {};
	const sandbox = {
		__: (text) => text,
		window: { open: vi.fn() },
		Promise,
		// The browser's timers, read when called, so a test's fake timers drive them.
		setTimeout: (...args) => setTimeout(...args),
		clearTimeout: (...args) => clearTimeout(...args),
		...overrides.globals,
	};
	sandbox.frappe = {
		provide(namespace) {
			namespace.split(".").reduce((scope, part) => (scope[part] ||= {}), sandbox);
		},
		ui: {
			form: {
				on(doctype, events) {
					form_handlers[doctype] = { ...form_handlers[doctype], ...events };
				},
			},
		},
		listview_settings: {},
		utils: {
			escape_html: (text) => String(text).replace(/[&<>"']/g, (char) => ESCAPES[char]),
			get_form_link: (doctype, name) => `/desk/${doctype.toLowerCase().replace(/ /g, "-")}/${encodeURIComponent(name)}`,
			guess_colour: () => "gray",
		},
		// Desk writes a user's date as MM-DD-YYYY by default.
		datetime: { str_to_user: (iso) => iso.split("-").slice(1).concat(iso.split("-")[0]).join("-") },
		...overrides.frappe,
	};
	const server = overrides.server || vi.fn();
	sandbox.hub_erp ||= {};
	sandbox.hub_erp.data ||= {
		call: vi.fn((method, args) => server(method, args)),
		read: vi.fn((first, method, args) => server(method, args)),
		act: vi.fn((method, args) => server(method, args)),
		askFirst: vi.fn((action, method, args) => server(method, args)),
		clear: vi.fn(),
		serverReason: (answer) => answer?.message || "",
	};
	vm.createContext(sandbox);
	for (const name of [names].flat()) {
		vm.runInContext(readFileSync(path.join(JS_DIR, name), "utf8"), sandbox, { filename: name });
	}
	return { sandbox, frappe: sandbox.frappe, hub_erp: sandbox.hub_erp, form_handlers, server };
}
