import { vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

export const set_route = vi.fn();

export const show_alert = vi.fn();

export const server = { calls: [], override: {} };

export class Refusal extends Error {}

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

const SHARED = { "Delivery Note": ["part_scan.js", "pack_finish.js"], "Pick List": ["part_scan.js", "pack_finish.js"] };

class BarcodeScanner {
	static made = [];

	constructor(opts) {
		Object.assign(this, { frm: opts.frm, opts, qty_field: opts.qty_field, prompt_qty: opts.prompt_qty });
		this.items_table_name = opts.items_table_name || "items";
		this.scan_barcode_field = opts.frm.fields_dict?.[opts.scan_field_name];
		this.has_last_scanned_warehouse = true;
		this.show_alert = vi.fn();
		this.clean_up = vi.fn();
		BarcodeScanner.made.push(this);
	}

	process_scan() {
		this.scan_barcode_field?.set_value("");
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

export function scanBox(frm, fieldname) {
	const box = { doctype: frm.doctype, docname: frm.doc.name, df: { fieldname, fieldtype: "Data" }, $input: { focus: vi.fn() } };
	box.set_model_value = (value) => {
		frm.doc[fieldname] = value;
		frm.doc.__unsaved = 1;
		return Promise.resolve();
	};
	box.set_value = (value) => (frm.doc[fieldname] === value ? Promise.resolve() : box.set_model_value(value));
	return box;
}

export function loadPlug(plug_script, doctype, { lines = [], prompted, frm } = {}) {
	const set_value = vi.fn((_doctype, name, field, value, _fieldtype, skip_dirty_trigger) => {
		const doc = lines.find((row) => row.name === name) || frm?.doc;
		if (doc[field] === value) return Promise.resolve();
		doc[field] = value;
		if (frm && !skip_dirty_trigger) frm.doc.__unsaved = 1;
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

export async function scanInto(plug_script, frm, scan_field, lines, data, { prompted, typed } = {}) {
	BarcodeScanner.made = [];
	set_route.mockReset();
	BarcodeScanner.next_scan = data;
	frm.is_new ||= () => false;
	const handlers = loadPlug(plug_script, frm.doctype, { lines, prompted, frm });
	if (typed !== undefined) {
		handlers.refresh(frm);
		await frm.fields_dict[scan_field].set_value(typed);
	}
	await handlers[scan_field](frm);
	await new Promise((resolve) => setTimeout(resolve));
	const [scanner] = BarcodeScanner.made;
	return { scanner, alerts: scanner ? scanner.show_alert.mock.calls : [] };
}
