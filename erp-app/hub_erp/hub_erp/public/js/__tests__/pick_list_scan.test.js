import { beforeEach, describe, expect, it, vi } from "vitest";
import { loadPlug, resetServer, scanInto, server } from "./part_scan_fake.js";

// A Pick List line as the ERP makes it: Qty in the line's UOM, Qty (in Stock UOM) and Picked Qty (in Stock UOM).
function line(item_code, { qty, stock_qty, picked_qty = 0 }) {
	return { doctype: "Pick List Item", name: `${item_code}-${stock_qty}`, idx: 1, item_code, qty, stock_qty, picked_qty };
}

function form(locations, doc = {}) {
	return {
		doctype: "Pick List",
		doc: { docstatus: 0, purpose: "Delivery", scan_mode: 1, pick_manually: 0, locations, ...doc },
		set_df_property: vi.fn(),
		set_value: vi.fn(),
		add_custom_button: vi.fn(),
		get_field: vi.fn(() => ({ $input: { focus: vi.fn() } })),
	};
}

function scan(frm, data, { prompted } = {}) {
	return scanInto("pick_list_scan.js", frm, "ship_queue_scan_part", frm.doc.locations, data, { prompted });
}

const BOLT = { item_code: "BOLT", stock_qty_per_scan: 1 };

describe("a draft Pick List for delivery in Scan Mode", () => {
	it("hides ERPNext's Scan Barcode box, so a scan is not counted twice", () => {
		const frm = form([]);
		loadPlug("pick_list_scan.js", "Pick List").refresh(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith("scan_barcode", "hidden", 1);
	});

	it("hides ERPNext's box as soon as Scan Mode is turned on", () => {
		const frm = form([], { scan_mode: 1 });
		loadPlug("pick_list_scan.js", "Pick List").scan_mode(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith("scan_barcode", "hidden", 1);
	});

	// The ERP's own scanner stops a line of 2 Box (20 units) after 2 scans, while Scan Mode's submit wants 20 picked.
	it("caps a line by its Qty in Stock UOM, not its Qty in the line's UOM", async () => {
		const locations = [line("BOLT", { qty: 2, stock_qty: 20, picked_qty: 2 })];
		await scan(form(locations), BOLT);
		expect(locations[0].picked_qty).toBe(3);
	});

	it("refuses a part that is not on the list, naming the Pick List", async () => {
		const locations = [line("BOLT", { qty: 2, stock_qty: 2 })];
		const { alerts } = await scan(form(locations), { item_code: "NUT", stock_qty_per_scan: 1 });
		expect(alerts).toEqual([["NUT is not on this Pick List.", "red"]]);
	});

	it("asks how many packages when ERPNext's Prompt Qty is on", async () => {
		const locations = [line("BOLT", { qty: 40, stock_qty: 40 })];
		await scan(form(locations, { prompt_qty: 1 }), BOLT, { prompted: 7 });
		expect(locations[0].picked_qty).toBe(7);
	});

	// With Pick Manually off, the ERP finds the bins again on every save and drops each line not yet picked.
	it("turns Pick Manually on at the first scan, so a save cannot move the lines", async () => {
		const frm = form([line("BOLT", { qty: 2, stock_qty: 2 })]);
		await scan(frm, BOLT);
		expect(frm.set_value).toHaveBeenCalledWith("pick_manually", 1);
	});
});

// The server has a Pick List in the flow only once it is saved so; until then the count waits for the form save.
describe("a Pick List the server does not have in the flow yet", () => {
	beforeEach(resetServer);

	it("counts a scan on a new Pick List and keeps it for the form save", async () => {
		const locations = [line("BOLT", { qty: 2, stock_qty: 2 })];
		const frm = { ...form(locations), is_new: () => true };
		await scan(frm, BOLT);
		expect(locations[0].picked_qty).toBe(1);
		expect(server.calls).toEqual([]);
	});

	it("keeps the count in the form after Scan Mode is turned on and not saved, and writes again after a save", async () => {
		const locations = [line("BOLT", { qty: 2, stock_qty: 2 })];
		const frm = form(locations, { name: "STO-PICK-1" });
		const handlers = loadPlug("pick_list_scan.js", "Pick List");
		handlers.scan_mode(frm);
		await scan(frm, BOLT);
		expect(locations[0].picked_qty).toBe(1);
		expect(server.calls).toEqual([]);

		handlers.after_save(frm);
		await scan(frm, BOLT);
		expect(locations[0].picked_qty).toBe(2);
		expect(server.calls.map(({ method }) => method)).toEqual(["hub_erp.shipping.scan.save_scan"]);
	});
});

describe("any other Pick List", () => {
	it.each([
		["Scan Mode is off", { scan_mode: 0 }],
		["it is for a Material Transfer", { purpose: "Material Transfer" }],
		["it is submitted", { docstatus: 1 }],
	])("keeps ERPNext's Scan Barcode box when %s", (_case, doc) => {
		const frm = form([], doc);
		loadPlug("pick_list_scan.js", "Pick List").refresh(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith("scan_barcode", "hidden", 0);
	});

	it("is not scanned by this script", async () => {
		const { scanner } = await scan(form([line("BOLT", { qty: 2, stock_qty: 2 })], { scan_mode: 0 }), BOLT);
		expect(scanner).toBeUndefined();
	});
});
