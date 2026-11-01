import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// ERPNext's scanner as far as the script uses it: it keeps its options, and its own `update_table` is a stub that
// stands for "the scan was counted on a line".
class BarcodeScanner {
	static made = [];

	constructor(opts) {
		this.frm = opts.frm;
		this.qty_field = opts.qty_field;
		this.max_qty_field = opts.max_qty_field;
		this.items_table_name = "items";
		this.has_last_scanned_warehouse = true;
		this.opts = opts;
		this.show_alert = vi.fn();
		this.clean_up = vi.fn();
		BarcodeScanner.made.push(this);
	}

	process_scan() {
		return this.update_table(this.next_scan);
	}

	update_table() {
		return Promise.resolve("counted");
	}
}

function loadForm() {
	const { form_handlers } = runDeskScript("delivery_note_scan.js", {
		globals: {
			erpnext: { utils: { BarcodeScanner } },
			flt: (value) => Number(value || 0),
			__: (text, args = []) => text.replace(/\{(\d+)\}/g, (_match, index) => args[index]),
		},
	});
	return form_handlers["Delivery Note"];
}

function form(doc) {
	return {
		doc: { docstatus: 0, ship_queue_scan: 1, items: [], ...doc },
		has_items: true,
		set_df_property: vi.fn(),
		fields_dict: { items: { grid: { set_column_disp: vi.fn() } } },
	};
}

function scanned(frm, item_code) {
	BarcodeScanner.made = [];
	BarcodeScanner.prototype.next_scan = { item_code };
	return loadForm().ship_queue_scan_part(frm);
}

describe("the Delivery Note a pick sheet was made for", () => {
	it("hides ERPNext's scan box and shows the Scanned Qty column", () => {
		const frm = form({});
		loadForm().refresh(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith("scan_barcode", "hidden", 1);
		expect(frm.fields_dict.items.grid.set_column_disp).toHaveBeenCalledWith("scanned_qty", true);
	});

	it("keeps ERPNext's scan box on a submitted note and still shows what was scanned", () => {
		const frm = form({ docstatus: 1 });
		loadForm().refresh(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith("scan_barcode", "hidden", 0);
		expect(frm.fields_dict.items.grid.set_column_disp).toHaveBeenCalledWith("scanned_qty", true);
	});

	it("scans with ERPNext's scanner, counting into Scanned Qty up to the line's Qty and adding no line", () => {
		const frm = form({ items: [{ item_code: "BOLT", qty: 2, scanned_qty: 0 }] });
		scanned(frm, "BOLT");
		const [scanner] = BarcodeScanner.made;
		expect(scanner.opts).toMatchObject({
			frm,
			scan_field_name: "ship_queue_scan_part",
			scan_api: "hub_erp.shipping.scan.scan_part",
			qty_field: "scanned_qty",
			max_qty_field: "qty",
			dont_allow_new_row: 1,
		});
		expect(scanner.opts.demand_ref_fields).toEqual(["item_code"]);
	});

	it("sends a scan straight to the line, not to ERPNext's quantity dialog", () => {
		const frm = form({ items: [{ item_code: "BOLT", qty: 2, scanned_qty: 0 }] });
		scanned(frm, "BOLT");
		expect(frm.has_items).toBe(false);
	});

	it("has no bin step", () => {
		scanned(form({ items: [{ item_code: "BOLT", qty: 2, scanned_qty: 0 }] }), "BOLT");
		expect(BarcodeScanner.made[0].has_last_scanned_warehouse).toBe(false);
	});

	it("counts a part that still has a quantity to scan", async () => {
		const frm = form({ items: [{ item_code: "BOLT", qty: 2, scanned_qty: 1 }] });
		await scanned(frm, "BOLT");
		expect(BarcodeScanner.made[0].show_alert).not.toHaveBeenCalled();
	});

	it("refuses a part that is not on the note, with a clear message", async () => {
		const frm = form({ items: [{ item_code: "BOLT", qty: 2, scanned_qty: 0 }] });
		await scanned(frm, "NUT");
		expect(BarcodeScanner.made[0].show_alert).toHaveBeenCalledWith("NUT is not on this Delivery Note.", "red");
	});

	it("refuses one more of a part that is fully scanned, with a clear message", async () => {
		const frm = form({
			items: [
				{ item_code: "BOLT", qty: 2, scanned_qty: 2 },
				{ item_code: "NUT", qty: 1, scanned_qty: 0 },
			],
		});
		await scanned(frm, "BOLT");
		expect(BarcodeScanner.made[0].show_alert).toHaveBeenCalledWith("All BOLT are scanned already.", "red");
	});

	it("counts a part that is on two lines on the one that is not full", async () => {
		const frm = form({
			items: [
				{ item_code: "BOLT", qty: 2, scanned_qty: 2 },
				{ item_code: "BOLT", qty: 3, scanned_qty: 1 },
			],
		});
		await scanned(frm, "BOLT");
		expect(BarcodeScanner.made[0].show_alert).not.toHaveBeenCalled();
	});
});

describe("any other Delivery Note", () => {
	it("keeps ERPNext's scan box and has no Scanned Qty column", () => {
		const frm = form({ ship_queue_scan: 0 });
		loadForm().refresh(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith("scan_barcode", "hidden", 0);
		expect(frm.fields_dict.items.grid.set_column_disp).toHaveBeenCalledWith("scanned_qty", false);
	});

	it("is not scanned by this script", () => {
		const frm = form({ ship_queue_scan: 0 });
		scanned(frm, "BOLT");
		expect(BarcodeScanner.made).toEqual([]);
		expect(frm.has_items).toBe(true);
	});
});
