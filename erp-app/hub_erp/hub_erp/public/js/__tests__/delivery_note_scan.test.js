import { describe, expect, it, vi } from "vitest";
import { loadPlug, scanInto } from "./part_scan_fake.js";

function loadForm() {
	return { handlers: loadPlug("delivery_note_scan.js", "Delivery Note") };
}

function line(item_code, stock_qty, scanned_qty = 0) {
	return {
		doctype: "Delivery Note Item",
		name: `${item_code}-${stock_qty}`,
		idx: 1,
		item_code,
		stock_qty,
		scanned_qty,
		warehouse: "Stores",
	};
}

function form(items, doc = {}) {
	return {
		doctype: "Delivery Note",
		doc: { docstatus: 0, ship_queue_scan: 1, items, ...doc },
		set_df_property: vi.fn(),
		add_custom_button: vi.fn(),
		get_field: vi.fn(() => ({ $input: { focus: vi.fn() } })),
		fields_dict: { items: { grid: { set_column_disp: vi.fn() } } },
	};
}

// Scans `data` into the note and returns the alerts the packer saw and the scanner.
function scan(frm, data, { prompted } = {}) {
	return scanInto("delivery_note_scan.js", frm, "ship_queue_scan_part", frm.doc.items, data, { prompted });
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

	// The packer opens a sheet by scanning it and then scans the parts with no click.
	it("puts the cursor in the Scan Part box each time the note is shown", () => {
		const frm = form([line("BOLT", 1)]);
		const { handlers } = loadForm();
		handlers.refresh(frm);
		handlers.refresh(frm);
		expect(frm.get_field).toHaveBeenCalledWith("ship_queue_scan_part");
		expect(frm.get_field.mock.results.map((r) => r.value.$input.focus.mock.calls.length)).toEqual([1, 1]);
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
	it("does not move the cursor when it opens", () => {
		const frm = form([], { ship_queue_scan: 0 });
		loadForm().handlers.refresh(frm);
		expect(frm.get_field).not.toHaveBeenCalled();
	});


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
