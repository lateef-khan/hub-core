// Runs a part scan plug (`part_scan.js` and the plug's script, as `doctype_js` loads them) against a fake of the ERP's
// scanner, so a test scans into the files that ship.
import { vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The route Desk was sent to, and where a test reads it.
export const set_route = vi.fn();

// The alerts Desk showed that were not the scanner's own (`frappe.show_alert`).
export const show_alert = vi.fn();

// The server of shipping/scan.py as far as the scripts call it. `calls` are the requests, in order. A test sets
// `override[method]` to answer a call itself: the answer, a promise of it, or a thrown `Refusal` (what `frappe.throw` is).
export const server = { calls: [], override: {} };

export class Refusal extends Error {}

// What the server answers when a test says nothing: the contract of shipping/scan.py `save_scan`, with the browser's
// own count (the scanner counted it first) as the line's new count and the stock lines below their quantity as short.
const defaults = (lines) => ({
	"hub_erp.shipping.scan.save_scan": ({ row }) => {
		const line = lines.find((l) => l.name === row);
		return { count: line.scanned_qty ?? line.picked_qty, short: short_lines(lines) };
	},
	"hub_erp.shipping.scan.still_short": () => ({ short: short_lines(lines) }),
});

export function short_lines(lines) {
	return lines
		.filter((l) => !l.service && (l.scanned_qty ?? l.picked_qty ?? 0) < l.stock_qty)
		.map((l) => l.name);
}

// The fake behind `hub_erp.data` (desk_script.js): a refusal rejects as data/call.js does, with the framework's answer in `answer`.
function serverOf(lines) {
	return (method, args) => {
		server.calls.push({ method, args });
		const answer = server.override[method] || defaults(lines)[method];
		return Promise.resolve()
			.then(() => answer(args))
			.catch((refusal) => {
				throw Object.assign(new Error(refusal.message), {
					answer: { _server_messages: JSON.stringify([JSON.stringify({ message: refusal.message })]) },
				});
			});
	};
}

export function resetServer() {
	server.calls = [];
	server.override = {};
	show_alert.mockReset();
}

// The scripts a DocType loads, in the order hooks.py `doctype_js` gives them.
const SHARED = { "Delivery Note": ["part_scan.js", "pack_finish.js"], "Pick List": ["part_scan.js", "pack_finish.js"] };

// The ERP's scanner as far as the scripts use it (barcode_scanner.js of the ERP version 16.50): `update_table` takes the row
// `get_row_to_modify_on_scan` gives, has `set_item` count the scan on it, and tells the packer what happened.
class BarcodeScanner {
	static made = [];

	constructor(opts) {
		Object.assign(this, { frm: opts.frm, opts, qty_field: opts.qty_field, prompt_qty: opts.prompt_qty });
		this.items_table_name = opts.items_table_name || "items";
		this.has_last_scanned_warehouse = true;
		this.show_alert = vi.fn();
		this.clean_up = vi.fn();
		BarcodeScanner.made.push(this);
	}

	process_scan() {
		return this.update_table(BarcodeScanner.next_scan);
	}

	update_table(data) {
		const row = this.get_row_to_modify_on_scan(data.item_code);
		if (!row) return Promise.reject();
		return this.set_item(row, data.item_code).then((qty) => {
			this.show_scan_message(row.idx, true, qty);
			return row;
		});
	}

	show_scan_message(idx, is_existing_row, qty) {
		this.show_alert(`Row #${idx}: Qty increased by ${qty}`, "green");
	}
}

// The form handlers `plug_script` registers for `doctype`. A count the scanner sets lands on the row of `lines`.
export function loadPlug(plug_script, doctype, { lines = [], prompted } = {}) {
	const set_value = vi.fn((_doctype, name, field, value) => {
		lines.find((row) => row.name === name)[field] = value;
		return Promise.resolve();
	});
	const { form_handlers } = runDeskScript([...SHARED[doctype], plug_script], {
		globals: {
			erpnext: { utils: { BarcodeScanner } },
			flt: (value) => Number(value || 0),
			__: (text, args = []) => text.replace(/\{(\d+)\}/g, (_match, index) => args[index]),
		},
		server: serverOf(lines),
		frappe: {
			flags: {},
			model: { set_value },
			set_route,
			show_alert,
			prompt: vi.fn((_field, callback) => callback({ value: prompted })),
		},
	});
	return form_handlers[doctype];
}

// Scans `data` into the box `scan_field` of the form and returns the alerts the packer saw and the scanner. The write of
// the scan (`save_scan`) has settled when it returns.
export async function scanInto(plug_script, frm, scan_field, lines, data, { prompted } = {}) {
	BarcodeScanner.made = [];
	set_route.mockReset();
	BarcodeScanner.next_scan = data;
	// A saved form, unless the test says it is new.
	frm.is_new ||= () => false;
	await loadPlug(plug_script, frm.doctype, { lines, prompted })[scan_field](frm);
	await new Promise((resolve) => setTimeout(resolve));
	const [scanner] = BarcodeScanner.made;
	return { scanner, alerts: scanner ? scanner.show_alert.mock.calls : [] };
}
