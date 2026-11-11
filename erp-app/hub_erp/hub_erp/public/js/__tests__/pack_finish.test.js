import { beforeEach, describe, expect, it, vi } from "vitest";
import { Refusal, loadPlug, resetServer, scanInto, server, set_route, short_lines, show_alert } from "./part_scan_fake.js";

const SAVE_SCAN = "hub_erp.shipping.scan.save_scan";
const SCAN_TRACKING = "hub_erp.shipping.scan.scan_tracking";
const SKIP_TRACKING = "hub_erp.shipping.scan.skip_tracking";
const STILL_SHORT = "hub_erp.shipping.scan.still_short";

// What `scan_part` answers (shipping/scan.py) for the "No tracking" code.
const NO_TRACKING = { no_tracking: 1 };
const BOLT = { item_code: "BOLT", stock_qty_per_scan: 1 };
const NUT = { item_code: "NUT", stock_qty_per_scan: 1 };

beforeEach(resetServer);

function line(item_code, stock_qty, scanned_qty = 0, extra = {}) {
	return { doctype: "Delivery Note Item", name: `ROW-${item_code}`, idx: 1, item_code, stock_qty, scanned_qty, ...extra };
}

// A pick sheet: 2 bolts and 1 nut to scan. The fields of the cursor are told apart by name.
function note(doc = {}, items = [line("BOLT", 2), line("NUT", 1)]) {
	const fields = {};
	return {
		doctype: "Delivery Note",
		doc: { name: "MAT-DN-1", docstatus: 0, ship_queue_scan: 1, items, ...doc },
		set_df_property: vi.fn(),
		fields_dict: { items: { grid: { set_column_disp: vi.fn() } } },
		get_field: vi.fn((name) => (fields[name] ||= { $input: { focus: vi.fn() } })),
		refresh_field: vi.fn(),
		add_custom_button: vi.fn(),
		save: vi.fn(() => Promise.resolve()),
		is_dirty: () => false,
		fields,
	};
}

const focused = (frm, field) => frm.fields[field]?.$input.focus.mock.calls.length ?? 0;
const handlers = (frm) => loadPlug("delivery_note_scan.js", "Delivery Note", { lines: frm.doc.items });
const settle = () => new Promise((resolve) => setTimeout(resolve));

function scanPart(frm, data) {
	return scanInto("delivery_note_scan.js", frm, "ship_queue_scan_part", frm.doc.items, data);
}

// The packer scans `text` into Scan Tracking.
async function scanTracking(frm, text) {
	frm.doc.ship_queue_scan_tracking = text;
	await handlers(frm).ship_queue_scan_tracking(frm);
	await settle();
}

// The server writes the number on the note and answers as shipping/scan.py `scan_tracking` does.
function serverTakes(frm, { code } = {}) {
	server.override[SCAN_TRACKING] = ({ text }) =>
		text === code ? { no_tracking: 1, short: short_lines(frm.doc.items) } : { tracking: text, short: short_lines(frm.doc.items) };
	server.override[SKIP_TRACKING] = () => ({ no_tracking: 1, short: short_lines(frm.doc.items) });
}

function finishButton(frm) {
	const [label, click] = frm.add_custom_button.mock.calls.find(([text]) => text === "Finish without tracking");
	return { label, click };
}

async function press(frm) {
	await finishButton(frm).click();
	await settle();
}

const submitted = (frm) => frm.save.mock.calls.filter(([action]) => action === "Submit").length;

describe("saving each scan", () => {
	it("writes a counted scan at once, to its line and in stock units", async () => {
		const frm = note({}, [line("BOLT", 24)]);
		await scanPart(frm, { item_code: "BOLT", uom: "Carton", stock_qty_per_scan: 12 });
		expect(server.calls).toEqual([
			{ method: SAVE_SCAN, args: { doctype: "Delivery Note", name: "MAT-DN-1", row: "ROW-BOLT", qty: 12 } },
		]);
	});

	it("saves nothing for a scan that is refused", async () => {
		const frm = note();
		await scanPart(frm, { item_code: "WASHER", stock_qty_per_scan: 1 });
		expect(server.calls).toEqual([]);
	});

	it("writes a Pick List scan too, into the same call", async () => {
		const items = [{ doctype: "Pick List Item", name: "L1", idx: 1, item_code: "BOLT", stock_qty: 2, picked_qty: 0 }];
		const pick = {
			doctype: "Pick List",
			doc: { name: "STO-PICK-1", docstatus: 0, purpose: "Delivery", scan_mode: 1, pick_manually: 1, locations: items },
			set_df_property: vi.fn(),
		};
		await scanInto("pick_list_scan.js", pick, "ship_queue_scan_part", items, BOLT);
		expect(server.calls).toEqual([
			{ method: SAVE_SCAN, args: { doctype: "Pick List", name: "STO-PICK-1", row: "L1", qty: 1 } },
		]);
	});

	it("writes scans one after the other, in the order scanned", async () => {
		const frm = note();
		let release;
		server.override[SAVE_SCAN] = ({ row }) =>
			row === "ROW-BOLT" ? new Promise((resolve) => (release = () => resolve({ count: 1, short: [] }))) : { count: 1, short: [] };

		const first = scanPart(frm, BOLT);
		await settle();
		await scanPart(frm, NUT);
		expect(server.calls.map(({ args }) => args.row)).toEqual(["ROW-BOLT"]);

		release();
		await first;
		await settle();
		expect(server.calls.map(({ args }) => args.row)).toEqual(["ROW-BOLT", "ROW-NUT"]);
	});

	it("takes the count of the line back when the server refuses the write, and says why", async () => {
		const frm = note();
		server.override[SAVE_SCAN] = () => {
			throw new Refusal("2 is more than the 1 left to scan on this line.");
		};
		await scanPart(frm, BOLT);
		expect(frm.doc.items[0].scanned_qty).toBe(0);
		expect(show_alert).toHaveBeenCalledWith({ message: "2 is more than the 1 left to scan on this line.", indicator: "red" });
	});

	it("keeps a scan still queued in the line's count when an earlier write answers", async () => {
		const frm = note();
		const releases = [];
		let count = 0;
		server.override[SAVE_SCAN] = () => new Promise((resolve) => releases.push(() => resolve({ count: ++count, short: [] })));
		const first = scanPart(frm, BOLT);
		await settle();
		const second = scanPart(frm, BOLT);
		await settle();
		expect(frm.doc.items[0].scanned_qty).toBe(2);

		releases[0]();
		await first;
		await settle();
		expect(frm.doc.items[0].scanned_qty).toBe(2);

		await settle();
		releases[1]();
		await second;
		await settle();
		expect(frm.doc.items[0].scanned_qty).toBe(2);
	});

	it("takes back only the refused scan when a later write fails", async () => {
		const frm = note();
		const answers = [];
		server.override[SAVE_SCAN] = () => new Promise((resolve, reject) => answers.push({ resolve, reject }));
		const first = scanPart(frm, BOLT);
		await settle();
		const second = scanPart(frm, BOLT);
		await settle();

		answers[0].resolve({ count: 1, short: ["ROW-BOLT", "ROW-NUT"] });
		await first;
		await settle();
		answers[1].reject(new Refusal("No connection."));
		await second;
		await settle();
		expect(frm.doc.items[0].scanned_qty).toBe(1);
	});

	// A save writes the browser's counts; a scan still queued after it would be added twice.
	it("holds a save of the form until every queued write is done", async () => {
		const frm = note();
		let release;
		server.override[SAVE_SCAN] = () => new Promise((resolve) => (release = () => resolve({ count: 1, short: [] })));
		const scanning = scanPart(frm, BOLT);
		await settle();

		let saved = false;
		const validated = Promise.resolve(handlers(frm).validate(frm)).then(() => (saved = true));
		await settle();
		expect(saved).toBe(false);

		release();
		await scanning;
		await validated;
		expect(saved).toBe(true);
	});
});

// A Pickup point's pick sheet is picked and packed by the same scans, but the buyer collects it: only Hand over submits it
// (shipping/actions.py), so the finish never does, with or without tracking.
describe("a pick sheet that waits for hand-over", () => {
	const pickup = () => note({ ship_queue_hand_over: 1 }, [line("BOLT", 1, 1), line("NUT", 1)]);

	it("is not submitted when the last part is scanned, and the packer is told it is packed", async () => {
		const frm = pickup();
		serverTakes(frm);
		await scanPart(frm, NUT);
		expect(submitted(frm)).toBe(0);
		expect(show_alert).toHaveBeenCalledWith({ message: "Packed. Press Hand over when the buyer collects it.", indicator: "green" });
	});

	it("is not submitted by a tracking number or the No tracking code either", async () => {
		const frm = pickup();
		serverTakes(frm);
		await scanTracking(frm, "TRACK-1");
		await scanPart(frm, NUT);
		await scanPart(frm, NO_TRACKING);
		expect(submitted(frm)).toBe(0);
	});

	it("has no Finish without tracking button", () => {
		const frm = pickup();
		handlers(frm).refresh(frm);
		expect(frm.add_custom_button).not.toHaveBeenCalled();
	});
});

describe("the Scan Tracking box", () => {
	it("puts the number on the note, at once, and empties the box", async () => {
		const frm = note();
		serverTakes(frm);
		await scanTracking(frm, "1Z999AA10123456784");
		expect(server.calls).toEqual([{ method: SCAN_TRACKING, args: { name: "MAT-DN-1", text: "1Z999AA10123456784" } }]);
		expect(frm.doc.lr_no).toBe("1Z999AA10123456784");
		expect(frm.doc.ship_queue_scan_tracking).toBe("");
		expect(show_alert).toHaveBeenCalledWith({ message: "Tracking number 1Z999AA10123456784 saved.", indicator: "green" });
	});

	it("refuses a value the server refuses: a red message, the number stays as it was, the cursor stays in the box", async () => {
		const frm = note({ lr_no: "OLD-1" });
		server.override[SCAN_TRACKING] = () => {
			throw new Refusal("MAT-DN-1 is a pick sheet number, not a tracking number.");
		};
		await scanTracking(frm, "MAT-DN-1");
		expect(frm.doc.lr_no).toBe("OLD-1");
		expect(show_alert).toHaveBeenCalledWith({ message: "MAT-DN-1 is a pick sheet number, not a tracking number.", indicator: "red" });
		expect(focused(frm, "ship_queue_scan_tracking")).toBe(1);
		expect(submitted(frm)).toBe(0);
	});

	it("opens another open pick sheet whose number is scanned, and writes no tracking", async () => {
		const frm = note({ lr_no: "OLD-1" });
		set_route.mockReset();
		server.override[SCAN_TRACKING] = () => ({ open_sheet: ["Form", "Delivery Note", "MAT-DN-2"] });
		await scanTracking(frm, "MAT-DN-2");
		expect(set_route).toHaveBeenCalledWith("Form", "Delivery Note", "MAT-DN-2");
		expect(frm.doc.lr_no).toBe("OLD-1");
		expect(submitted(frm)).toBe(0);
	});

	it("sends nothing when the box is empty", async () => {
		const frm = note();
		await scanTracking(frm, "   ");
		expect(server.calls).toEqual([]);
	});

	it("is left alone on a note that is not a pick sheet", async () => {
		const frm = note({ ship_queue_scan: 0 });
		await scanTracking(frm, "1Z999AA10123456784");
		expect(server.calls).toEqual([]);
	});

	it("shows the note's Transporter under the box", () => {
		const frm = note({ transporter: "UPS", transporter_name: "UPS Ground" });
		handlers(frm).refresh(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith("ship_queue_scan_tracking", "description", "Transporter: UPS Ground");
	});

	it("says so when the note has no Transporter yet", () => {
		const frm = note();
		handlers(frm).refresh(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith(
			"ship_queue_scan_tracking",
			"description",
			"No Transporter yet. Choose it in Transporter Info."
		);
	});

	it("follows a change of Transporter", () => {
		const frm = note({ transporter: "FEDEX", transporter_name: "FedEx" });
		handlers(frm).transporter(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith("ship_queue_scan_tracking", "description", "Transporter: FedEx");
	});
});

describe("the Finish without tracking button", () => {
	it("is on a pick sheet", () => {
		const frm = note();
		handlers(frm).refresh(frm);
		expect(finishButton(frm).label).toBe("Finish without tracking");
	});

	it("is not on a note that is not a pick sheet", () => {
		const frm = note({ ship_queue_scan: 0 });
		handlers(frm).refresh(frm);
		expect(frm.add_custom_button).not.toHaveBeenCalled();
	});
});

// The rule of the captain's D5: finish when every part is scanned and tracking (or "No tracking") is given, in any order.
describe("auto finish", () => {
	it("submits when the last part is scanned after the tracking number", async () => {
		const frm = note({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		await scanTracking(frm, "TRACK-1");
		expect(submitted(frm)).toBe(0);

		await scanPart(frm, NUT);
		expect(submitted(frm)).toBe(1);
	});

	it("submits when the tracking number is scanned after the last part", async () => {
		const frm = note({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		await scanPart(frm, NUT);
		expect(submitted(frm)).toBe(0);

		await scanTracking(frm, "TRACK-1");
		expect(submitted(frm)).toBe(1);
	});

	it("submits when the No tracking code is scanned in Scan Part after the last part", async () => {
		const frm = note({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		await scanPart(frm, NUT);
		await scanPart(frm, NO_TRACKING);
		expect(server.calls.at(-1)).toEqual({ method: SKIP_TRACKING, args: { name: "MAT-DN-1" } });
		expect(submitted(frm)).toBe(1);
	});

	it("submits when the No tracking code is scanned in Scan Tracking after the last part", async () => {
		const frm = note({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm, { code: "NO-TRACKING" });
		await scanPart(frm, NUT);
		await scanTracking(frm, "NO-TRACKING");
		expect(submitted(frm)).toBe(1);
	});

	it("submits when the No tracking code comes first and the last part after it", async () => {
		const frm = note({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		await scanPart(frm, NO_TRACKING);
		expect(submitted(frm)).toBe(0);

		await scanPart(frm, NUT);
		expect(submitted(frm)).toBe(1);
	});

	it("submits on the button when every part is scanned", async () => {
		const frm = note({}, [line("BOLT", 1, 1), line("NUT", 1, 1)]);
		serverTakes(frm);
		handlers(frm).refresh(frm);
		await press(frm);
		expect(submitted(frm)).toBe(1);
	});

	it("waits on the button for the parts, then submits at the last part", async () => {
		const frm = note({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		handlers(frm).refresh(frm);
		await press(frm);
		expect(submitted(frm)).toBe(0);

		await scanPart(frm, NUT);
		expect(submitted(frm)).toBe(1);
	});

	it("does not submit with parts still to scan, however the tracking came", async () => {
		const frm = note();
		serverTakes(frm);
		await scanTracking(frm, "TRACK-1");
		expect(submitted(frm)).toBe(0);
		expect(frm.doc.lr_no).toBe("TRACK-1");
	});

	it("does not submit with every part scanned and no tracking given", async () => {
		const frm = note({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		await scanPart(frm, NUT);
		expect(submitted(frm)).toBe(0);
	});

	it("takes a note that already carries a Transport Receipt No as having tracking", async () => {
		const frm = note({ lr_no: "TRACK-0" }, [line("BOLT", 1, 1), line("NUT", 1)]);
		await scanPart(frm, NUT);
		expect(submitted(frm)).toBe(1);
	});

	it("needs no scan for a line of a service", async () => {
		const frm = note({}, [line("NUT", 1), line("DELIVERY", 1, 0, { service: true })]);
		serverTakes(frm);
		await scanTracking(frm, "TRACK-1");
		await scanPart(frm, NUT);
		expect(submitted(frm)).toBe(1);
	});

	it("does not remember No tracking from the note the form showed before", async () => {
		const frm = note({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		await scanPart(frm, NO_TRACKING);

		// The form object is the same for every Delivery Note; another note is opened in it.
		frm.doc = { ...frm.doc, name: "MAT-DN-2", items: [line("BOLT", 1, 1), line("NUT", 1)] };
		await scanPart(frm, NUT);
		expect(submitted(frm)).toBe(0);
	});

	it("submits without the Permanently Submit? question, and says it is done", async () => {
		const frm = note({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		frm.savesubmit = vi.fn();
		serverTakes(frm);
		await scanTracking(frm, "TRACK-1");
		await scanPart(frm, NUT);
		expect(frm.save).toHaveBeenCalledWith("Submit");
		expect(frm.savesubmit).not.toHaveBeenCalled();
		expect(show_alert).toHaveBeenCalledWith({ message: "Done. Scan the next sheet.", indicator: "green" });
	});

	it("does not say it is done when the submit fails", async () => {
		const frm = note({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		frm.save = vi.fn(() => Promise.reject());
		serverTakes(frm);
		await scanTracking(frm, "TRACK-1");
		await scanPart(frm, NUT);
		expect(show_alert).not.toHaveBeenCalledWith({ message: "Done. Scan the next sheet.", indicator: "green" });
	});
});

describe("where the cursor goes", () => {
	it("moves to Scan Tracking after the last part, while tracking is missing", async () => {
		const frm = note({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		await scanPart(frm, NUT);
		expect(focused(frm, "ship_queue_scan_tracking")).toBe(1);
	});

	it("stays in Scan Part while a part is still to scan", async () => {
		const frm = note();
		serverTakes(frm);
		await scanPart(frm, BOLT);
		expect(focused(frm, "ship_queue_scan_tracking")).toBe(0);
	});

	// The server says which lines are short; a service line needs no scan, also when it has a warehouse.
	it("opens a sheet in Scan Tracking when the server says every part is scanned, with a service line unscanned", async () => {
		const frm = note({}, [line("BOLT", 2, 2), line("FREIGHT", 1, 0, { service: true, warehouse: "Stores" })]);
		handlers(frm).refresh(frm);
		await settle();
		expect(server.calls).toEqual([{ method: STILL_SHORT, args: { name: "MAT-DN-1" } }]);
		expect(focused(frm, "ship_queue_scan_tracking")).toBe(1);
	});

	it("opens a sheet in Scan Part while a part is still to scan", async () => {
		const frm = note({}, [line("BOLT", 2, 1, { warehouse: "Stores" })]);
		handlers(frm).refresh(frm);
		await settle();
		expect(focused(frm, "ship_queue_scan_part")).toBe(1);
		expect(focused(frm, "ship_queue_scan_tracking")).toBe(0);
	});

	it("leaves the cursor in Scan Part when every part is scanned and tracking is in", async () => {
		const frm = note({ lr_no: "TRACK-0" }, [line("BOLT", 2, 2)]);
		handlers(frm).refresh(frm);
		await settle();
		expect(focused(frm, "ship_queue_scan_tracking")).toBe(0);
	});

	it("leaves the cursor in Scan Part, with no message, when the server refuses (a user who may only read)", async () => {
		const frm = note({}, [line("BOLT", 2, 2)]);
		server.override[STILL_SHORT] = () => {
			throw new Refusal("no right");
		};
		handlers(frm).refresh(frm);
		await settle();
		expect(focused(frm, "ship_queue_scan_tracking")).toBe(0);
		expect(show_alert).not.toHaveBeenCalled();
	});

	it("goes back to Scan Part after tracking, while a part is still to scan", async () => {
		const frm = note();
		serverTakes(frm);
		await scanTracking(frm, "TRACK-1");
		expect(focused(frm, "ship_queue_scan_part")).toBe(1);
	});
});
