import { describe, expect, it, vi } from "vitest";
import { scanBox, scanInto, set_route, show_alert } from "./part_scan_fake.js";

const NEXT_SHEET = { open_sheet: ["Form", "Delivery Note", "SHIP-2"] };

function form({ dirty = false, save = () => Promise.resolve() } = {}) {
	const items = [{ doctype: "Delivery Note Item", name: "BOLT-2", idx: 1, item_code: "BOLT", stock_qty: 2, scanned_qty: 1 }];
	return {
		doctype: "Delivery Note",
		doc: { name: "SHIP-1", docstatus: 0, ship_queue_scan: 1, items },
		set_df_property: vi.fn(),
		is_dirty: () => dirty,
		save: vi.fn(save),
	};
}

function scan(frm, data) {
	return scanInto("delivery_note_scan.js", frm, "ship_queue_scan_part", frm.doc.items, data);
}

describe("a sheet number scanned into the Scan Part box", () => {
	it("opens that sheet", async () => {
		const frm = form();
		await scan(frm, NEXT_SHEET);
		expect(set_route).toHaveBeenCalledWith("Form", "Delivery Note", "SHIP-2");
	});

	it("counts nothing and refuses nothing", async () => {
		const frm = form();
		const { alerts } = await scan(frm, NEXT_SHEET);
		expect(frm.doc.items[0].scanned_qty).toBe(1);
		expect(alerts).toEqual([]);
	});

	it("saves the scans of the sheet it leaves first", async () => {
		const frm = form({ dirty: true });
		await scan(frm, NEXT_SHEET);
		expect(frm.save).toHaveBeenCalledTimes(1);
		expect(frm.save.mock.invocationCallOrder[0]).toBeLessThan(set_route.mock.invocationCallOrder[0]);
	});

	it("stays on the sheet when it cannot be saved", async () => {
		const frm = form({ dirty: true, save: () => Promise.reject() });
		await scan(frm, NEXT_SHEET);
		expect(set_route).not.toHaveBeenCalled();
	});

	it("opens it from a Pick List too, and leaves Pick Manually as it was", async () => {
		const pick = {
			doctype: "Pick List",
			doc: { docstatus: 0, purpose: "Delivery", scan_mode: 1, pick_manually: 0, locations: [] },
			set_df_property: vi.fn(),
			set_value: vi.fn(),
			is_dirty: () => false,
		};
		await scanInto("pick_list_scan.js", pick, "ship_queue_scan_part", [], { open_sheet: ["Form", "Pick List", "PICK-2"] });
		expect(set_route).toHaveBeenCalledWith("Form", "Pick List", "PICK-2");
		expect(pick.set_value).not.toHaveBeenCalled();
	});
});

describe("the sheet's own number scanned into its Scan Part box", () => {
	const THIS_SHEET = { open_sheet: ["Form", "Delivery Note", "SHIP-1"] };

	it("says it is already open, and neither saves nor reloads the sheet", async () => {
		const frm = form({ dirty: true });
		show_alert.mockReset();
		const { alerts } = await scan(frm, THIS_SHEET);
		expect(show_alert).toHaveBeenCalledWith({ message: "SHIP-1 is already open.", indicator: "blue" });
		expect(frm.save).not.toHaveBeenCalled();
		expect(set_route).not.toHaveBeenCalled();
		expect(frm.doc.items[0].scanned_qty).toBe(1);
		expect(alerts).toEqual([]);
	});
});

describe("a scan typed into the Scan Part box of a saved sheet with no changes", () => {
	const BOX = "ship_queue_scan_part";

	function shownSheet() {
		const frm = {
			...form(),
			add_custom_button: vi.fn(),
			is_dirty: () => Boolean(frm.doc.__unsaved),
		};
		const box = scanBox(frm, BOX);
		frm.get_field = (fieldname) => (fieldname === BOX ? box : { $input: { focus: vi.fn() } });
		frm.fields_dict = { [BOX]: box, items: { grid: { set_column_disp: vi.fn() } } };
		return frm;
	}

	function typeAndScan(frm, typed, data) {
		return scanInto("delivery_note_scan.js", frm, BOX, frm.doc.items, data, { typed });
	}

	it("leaves the sheet saved when it is the sheet's own number", async () => {
		const frm = shownSheet();
		await typeAndScan(frm, "SHIP-1", { open_sheet: ["Form", "Delivery Note", "SHIP-1"] });
		expect(frm.is_dirty()).toBe(false);
	});

	it("opens another sheet without saving this one", async () => {
		const frm = shownSheet();
		await typeAndScan(frm, "SHIP-2", NEXT_SHEET);
		expect(frm.save).not.toHaveBeenCalled();
		expect(set_route).toHaveBeenCalledWith("Form", "Delivery Note", "SHIP-2");
	});

	it("leaves the sheet saved when the part is not on it", async () => {
		const frm = shownSheet();
		await typeAndScan(frm, "NUT", { item_code: "NUT", stock_qty_per_scan: 1 });
		expect(frm.is_dirty()).toBe(false);
		expect(frm.doc.items[0].scanned_qty).toBe(1);
	});

	it("keeps a change made before the scan unsaved", async () => {
		const frm = shownSheet();
		frm.doc.__unsaved = 1;
		await typeAndScan(frm, "SHIP-1", { open_sheet: ["Form", "Delivery Note", "SHIP-1"] });
		expect(frm.is_dirty()).toBe(true);
	});
});
