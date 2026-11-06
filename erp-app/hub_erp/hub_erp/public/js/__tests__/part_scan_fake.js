// Runs a part scan plug (`part_scan.js` and the plug's script, as `doctype_js` loads them) against a fake of ERPNext's
// scanner, so a test scans into the files that ship.
import { vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The route Desk was sent to, and where a test reads it.
export const set_route = vi.fn();

// ERPNext's scanner as far as the scripts use it (barcode_scanner.js of ERPNext 16.50): `update_table` takes the row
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
	const { form_handlers } = runDeskScript(["part_scan.js", plug_script], {
		globals: {
			erpnext: { utils: { BarcodeScanner } },
			flt: (value) => Number(value || 0),
			__: (text, args = []) => text.replace(/\{(\d+)\}/g, (_match, index) => args[index]),
		},
		frappe: {
			flags: {},
			model: { set_value },
			set_route,
			prompt: vi.fn((_field, callback) => callback({ value: prompted })),
		},
	});
	return form_handlers[doctype];
}

// Scans `data` into the box `scan_field` of the form and returns the alerts the packer saw and the scanner.
export async function scanInto(plug_script, frm, scan_field, lines, data, { prompted } = {}) {
	BarcodeScanner.made = [];
	set_route.mockReset();
	BarcodeScanner.next_scan = data;
	await loadPlug(plug_script, frm.doctype, { lines, prompted })[scan_field](frm);
	await new Promise((resolve) => setTimeout(resolve));
	const [scanner] = BarcodeScanner.made;
	return { scanner, alerts: scanner ? scanner.show_alert.mock.calls : [] };
}
