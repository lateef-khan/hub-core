import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// ERPNext's scanner as far as the script uses it (barcode_scanner.js of ERPNext 16.50): `update_table` takes the row
// `get_row_to_modify_on_scan` gives, has `set_item` count the scan on it, and tells the packer what happened.
class BarcodeScanner {
	static made = [];

	constructor(opts) {
		Object.assign(this, { frm: opts.frm, opts, qty_field: opts.qty_field, prompt_qty: opts.prompt_qty });
		this.items_table_name = "items";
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

function loadForm(prompted, items = []) {
	const set_value = vi.fn((doctype, name, field, value) => {
		items.find((row) => row.name === name)[field] = value;
		return Promise.resolve();
	});
	const { form_handlers } = runDeskScript("delivery_note_scan.js", {
		globals: {
			erpnext: { utils: { BarcodeScanner } },
			flt: (value) => Number(value || 0),
			__: (text, args = []) => text.replace(/\{(\d+)\}/g, (_match, index) => args[index]),
		},
		frappe: {
			flags: {},
			model: { set_value },
			prompt: vi.fn((_field, callback) => callback({ value: prompted })),
		},
	});
	return { handlers: form_handlers["Delivery Note"], set_value };
}

function line(item_code, stock_qty, scanned_qty = 0) {
	return { doctype: "Delivery Note Item", name: `${item_code}-${stock_qty}`, idx: 1, item_code, stock_qty, scanned_qty };
}

function form(items, doc = {}) {
	return {
		doc: { docstatus: 0, ship_queue_scan: 1, items, ...doc },
		set_df_property: vi.fn(),
		fields_dict: { items: { grid: { set_column_disp: vi.fn() } } },
	};
}

// Scans `data` into the note and returns the alerts the packer saw and the scanner.
async function scan(frm, data, { prompted } = {}) {
	BarcodeScanner.made = [];
	BarcodeScanner.next_scan = data;
	await loadForm(prompted, frm.doc.items).handlers.ship_queue_scan_part(frm);
	await new Promise((resolve) => setTimeout(resolve));
	const [scanner] = BarcodeScanner.made;
	return { scanner, alerts: scanner ? scanner.show_alert.mock.calls : [] };
}

describe("the Delivery Note a pick sheet was made for", () => {
	it("hides ERPNext's scan box and shows the Scanned Qty column", () => {
		const frm = form([]);
		loadForm().handlers.refresh(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith("scan_barcode", "hidden", 1);
		expect(frm.fields_dict.items.grid.set_column_disp).toHaveBeenCalledWith("scanned_qty", true);
	});

	it("keeps ERPNext's scan box on a submitted note and still shows what was scanned", () => {
		const frm = form([], { docstatus: 1 });
		loadForm().handlers.refresh(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith("scan_barcode", "hidden", 0);
		expect(frm.fields_dict.items.grid.set_column_disp).toHaveBeenCalledWith("scanned_qty", true);
	});

	it("scans with ERPNext's scanner into Scanned Qty, capped by the line's Qty in Stock UOM, adding no line", async () => {
		const frm = form([line("BOLT", 2)]);
		const { scanner } = await scan(frm, { item_code: "BOLT", stock_qty_per_scan: 1 });
		expect(scanner.opts).toMatchObject({
			frm,
			scan_field_name: "ship_queue_scan_part",
			scan_api: "hub_erp.shipping.scan.scan_part",
			qty_field: "scanned_qty",
			max_qty_field: "stock_qty",
			dont_allow_new_row: 1,
		});
	});

	it("has no bin step", async () => {
		const { scanner } = await scan(form([line("BOLT", 2)]), { item_code: "BOLT", stock_qty_per_scan: 1 });
		expect(scanner.has_last_scanned_warehouse).toBe(false);
	});

	it("counts one for a scan, however many lines the note has", async () => {
		const items = [line("BOLT", 4, 1)];
		const { alerts } = await scan(form(items), { item_code: "BOLT", stock_qty_per_scan: 1 });
		expect(items[0].scanned_qty).toBe(2);
		expect(alerts).toEqual([["Row #1: Qty increased by 1", "green"]]);
	});

	it("counts a pack scan as what is in the pack", async () => {
		const items = [line("BOLT", 24, 0)];
		await scan(form(items), { item_code: "BOLT", uom: "Carton", stock_qty_per_scan: 12 });
		expect(items[0].scanned_qty).toBe(12);
	});

	it("refuses a pack that is bigger than what is left, with a clear message", async () => {
		const items = [line("BOLT", 24, 20)];
		const { alerts } = await scan(form(items), { item_code: "BOLT", stock_qty_per_scan: 12 });
		expect(items[0].scanned_qty).toBe(20);
		expect(alerts).toEqual([["One scan of BOLT counts 12, and only 4 are left to scan.", "red"]]);
	});

	it("puts a pack on the line that has room for it", async () => {
		const items = [line("BOLT", 5, 0), line("BOLT", 24, 0)];
		await scan(form(items), { item_code: "BOLT", stock_qty_per_scan: 12 });
		expect(items.map((row) => row.scanned_qty)).toEqual([0, 12]);
	});

	it("refuses a part that is not on the note, with a clear message", async () => {
		const items = [line("BOLT", 2)];
		const { alerts } = await scan(form(items), { item_code: "NUT", stock_qty_per_scan: 1 });
		expect(alerts).toEqual([["NUT is not on this Delivery Note.", "red"]]);
		expect(items[0].scanned_qty).toBe(0);
	});

	it("refuses a bin label, with a clear message", async () => {
		const items = [line("BOLT", 2)];
		const { alerts } = await scan(form(items), { warehouse: "Shelf A - CO", stock_qty_per_scan: 1 });
		expect(alerts).toEqual([["Scan a part, not a bin.", "red"]]);
		expect(items[0].scanned_qty).toBe(0);
	});

	it("refuses one more of a part that is fully scanned, with a clear message", async () => {
		const items = [line("BOLT", 2, 2), line("NUT", 1)];
		const { alerts } = await scan(form(items), { item_code: "BOLT", stock_qty_per_scan: 1 });
		expect(alerts).toEqual([["All BOLT are scanned already.", "red"]]);
		expect(items[0].scanned_qty).toBe(2);
	});

	it("asks how many packages when Prompt Qty is on, and counts that many", async () => {
		const items = [line("BOLT", 40, 0)];
		const { alerts } = await scan(form(items, { ship_queue_prompt_qty: 1 }), { item_code: "BOLT", stock_qty_per_scan: 1 }, { prompted: 7 });
		expect(items[0].scanned_qty).toBe(7);
		expect(alerts).toEqual([["Row #1: Qty increased by 7", "green"]]);
	});

	it("counts the packages entered in packs when Prompt Qty is on", async () => {
		const items = [line("BOLT", 48, 0)];
		await scan(form(items, { ship_queue_prompt_qty: 1 }), { item_code: "BOLT", stock_qty_per_scan: 12 }, { prompted: 3 });
		expect(items[0].scanned_qty).toBe(36);
	});

	it("refuses a count past what is left on the line", async () => {
		const items = [line("BOLT", 10, 4)];
		const { alerts } = await scan(form(items, { ship_queue_prompt_qty: 1 }), { item_code: "BOLT", stock_qty_per_scan: 1 }, { prompted: 7 });
		expect(items[0].scanned_qty).toBe(4);
		expect(alerts).toEqual([["7 is more than the 6 left to scan of BOLT.", "red"]]);
	});

	it("refuses a count of zero or less", async () => {
		const items = [line("BOLT", 10, 4)];
		const { alerts } = await scan(form(items, { ship_queue_prompt_qty: 1 }), { item_code: "BOLT", stock_qty_per_scan: 1 }, { prompted: 0 });
		expect(items[0].scanned_qty).toBe(4);
		expect(alerts).toHaveLength(1);
		expect(alerts[0][1]).toBe("red");
	});
});

describe("any other Delivery Note", () => {
	it("keeps ERPNext's scan box and has no Scanned Qty column", () => {
		const frm = form([], { ship_queue_scan: 0 });
		loadForm().handlers.refresh(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith("scan_barcode", "hidden", 0);
		expect(frm.fields_dict.items.grid.set_column_disp).toHaveBeenCalledWith("scanned_qty", false);
	});

	it("is not scanned by this script", async () => {
		const { scanner } = await scan(form([line("BOLT", 2)], { ship_queue_scan: 0 }), { item_code: "BOLT" });
		expect(scanner).toBeUndefined();
	});
});
