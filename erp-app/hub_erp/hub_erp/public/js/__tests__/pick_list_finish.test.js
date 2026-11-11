import { beforeEach, describe, expect, it, vi } from "vitest";
import { Refusal, loadPlug, resetServer, scanInto, server, short_lines, show_alert } from "./part_scan_fake.js";

const SCAN_TRACKING = "hub_erp.shipping.scan.scan_tracking";
const SKIP_TRACKING = "hub_erp.shipping.scan.skip_tracking";
const STILL_SHORT = "hub_erp.shipping.scan.still_short";
const FINISH = "hub_erp.shipping.finish.finish_pick_list";

const NO_TRACKING = { no_tracking: 1 };
const BOLT = { item_code: "BOLT", stock_qty_per_scan: 1 };
const NUT = { item_code: "NUT", stock_qty_per_scan: 1 };

beforeEach(resetServer);

function line(item_code, stock_qty, picked_qty = 0) {
	return { doctype: "Pick List Item", name: `ROW-${item_code}`, idx: 1, item_code, stock_qty, picked_qty };
}

// A Pick List in the flow with 1 bolt and 1 nut to pick.
function pick_list(doc = {}, locations = [line("BOLT", 1), line("NUT", 1)], { dirty = false } = {}) {
	const fields = {};
	return {
		doctype: "Pick List",
		doc: { name: "STO-PICK-1", docstatus: 0, purpose: "Delivery", scan_mode: 1, pick_manually: 1, locations, ...doc },
		set_df_property: vi.fn(),
		set_value: vi.fn(),
		get_field: vi.fn((name) => (fields[name] ||= { $input: { focus: vi.fn() } })),
		refresh_field: vi.fn(),
		add_custom_button: vi.fn(),
		save: vi.fn(() => Promise.resolve()),
		reload_doc: vi.fn(() => Promise.resolve()),
		is_dirty: () => dirty,
		is_new: () => false,
		fields,
	};
}

const focused = (frm, field) => frm.fields[field]?.$input.focus.mock.calls.length ?? 0;
const handlers = (frm) => loadPlug("pick_list_scan.js", "Pick List", { lines: frm.doc.locations });
const settle = () => new Promise((resolve) => setTimeout(resolve));
const finishes = () => server.calls.filter(({ method }) => method === FINISH);

// The server answers as shipping/finish.py does: the notes it made.
function serverFinishes(notes = ["MAT-DN-1"]) {
	server.override[FINISH] = ({ name }) => ({ pick_list: name, delivery_notes: notes });
}

// The server writes the number on the list and answers as shipping/scan.py `scan_tracking` does.
function serverTakes(frm) {
	server.override[SCAN_TRACKING] = ({ text }) => ({ tracking: text, short: short_lines(frm.doc.locations) });
	server.override[SKIP_TRACKING] = () => ({ no_tracking: 1, short: short_lines(frm.doc.locations) });
	serverFinishes();
}

const scanPart = (frm, data) => scanInto("pick_list_scan.js", frm, "ship_queue_scan_part", frm.doc.locations, data);

async function scanTracking(frm, text) {
	frm.doc.ship_queue_scan_tracking = text;
	await handlers(frm).ship_queue_scan_tracking(frm);
	await settle();
}

describe("the Scan Tracking box of a Pick List", () => {
	it("keeps the number on the list, at once, and empties the box", async () => {
		const frm = pick_list();
		serverTakes(frm);
		await scanTracking(frm, "1Z999AA10123456784");
		expect(server.calls).toEqual([
			{ method: SCAN_TRACKING, args: { doctype: "Pick List", name: "STO-PICK-1", text: "1Z999AA10123456784" } },
		]);
		expect(frm.doc.ship_queue_tracking_no).toBe("1Z999AA10123456784");
		expect(frm.doc.ship_queue_scan_tracking).toBe("");
	});

	it("is left alone on a Pick List that is not in the flow", async () => {
		const frm = pick_list({ scan_mode: 0 });
		await scanTracking(frm, "1Z999AA10123456784");
		expect(server.calls).toEqual([]);
	});

	it("shows the list's Transporter under the box", () => {
		const frm = pick_list({ ship_queue_transporter: "UPS" });
		handlers(frm).refresh(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith("ship_queue_scan_tracking", "description", "Transporter: UPS");
	});

	it("says so when the list has no Transporter yet", () => {
		const frm = pick_list();
		handlers(frm).refresh(frm);
		expect(frm.set_df_property).toHaveBeenCalledWith(
			"ship_queue_scan_tracking",
			"description",
			"No Transporter yet. Choose it in the Transporter field."
		);
	});
});

// The captain's D5: finish when every part is scanned and tracking (or "No tracking") is given, in any order.
describe("the finish of a Pick List", () => {
	it("finishes on the server when the last part is scanned after the tracking number", async () => {
		const frm = pick_list({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		await scanTracking(frm, "TRACK-1");
		expect(finishes()).toEqual([]);

		await scanPart(frm, NUT);
		expect(finishes()).toEqual([{ method: FINISH, args: { name: "STO-PICK-1", no_tracking: 0 } }]);
	});

	it("finishes when the tracking number is scanned after the last part", async () => {
		const frm = pick_list({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		await scanPart(frm, NUT);
		expect(finishes()).toEqual([]);

		await scanTracking(frm, "TRACK-1");
		expect(finishes()).toHaveLength(1);
	});

	it("finishes with no tracking when the No tracking code is scanned in Scan Part after the last part", async () => {
		const frm = pick_list({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		await scanPart(frm, NUT);
		await scanPart(frm, NO_TRACKING);
		expect(server.calls.filter(({ method }) => method === SKIP_TRACKING)).toEqual([
			{ method: SKIP_TRACKING, args: { doctype: "Pick List", name: "STO-PICK-1" } },
		]);
		expect(finishes()).toEqual([{ method: FINISH, args: { name: "STO-PICK-1", no_tracking: 1 } }]);
	});

	it("finishes on the Finish without tracking button when every part is scanned", async () => {
		const frm = pick_list({}, [line("BOLT", 1, 1), line("NUT", 1, 1)]);
		serverTakes(frm);
		handlers(frm).refresh(frm);
		const [label, click] = frm.add_custom_button.mock.calls.find(([text]) => text === "Finish without tracking");
		expect(label).toBe("Finish without tracking");
		await click();
		await settle();
		expect(finishes()).toEqual([{ method: FINISH, args: { name: "STO-PICK-1", no_tracking: 1 } }]);
	});

	it("does not finish with parts still to scan, or with no tracking given", async () => {
		const frm = pick_list();
		serverTakes(frm);
		await scanTracking(frm, "TRACK-1");
		await scanPart(frm, BOLT);

		const done = pick_list({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(done);
		await scanPart(done, NUT);
		expect(finishes()).toEqual([]);
	});

	it("takes a list that already carries a tracking number as having tracking", async () => {
		const frm = pick_list({ ship_queue_tracking_no: "TRACK-0" }, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverFinishes();
		await scanPart(frm, NUT);
		expect(finishes()).toEqual([{ method: FINISH, args: { name: "STO-PICK-1", no_tracking: 0 } }]);
	});

	it("does not submit the form itself: the server submits the list and its note", async () => {
		const frm = pick_list({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		await scanTracking(frm, "TRACK-1");
		await scanPart(frm, NUT);
		expect(frm.save).not.toHaveBeenCalled();
	});

	it("says what was submitted, and shows the list as it is now", async () => {
		const frm = pick_list({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		serverFinishes(["MAT-DN-1", "MAT-DN-2"]);
		await scanTracking(frm, "TRACK-1");
		await scanPart(frm, NUT);
		expect(show_alert).toHaveBeenCalledWith({
			message: "Done. STO-PICK-1 and Delivery Note MAT-DN-1, MAT-DN-2 are submitted. Scan the next sheet.",
			indicator: "green",
		});
		expect(frm.reload_doc).toHaveBeenCalled();
	});

	it("says a note for a Pickup point waits for Hand over instead of saying it is submitted", async () => {
		const frm = pick_list({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		server.override[FINISH] = () => ({ pick_list: "STO-PICK-1", delivery_notes: ["MAT-DN-1"], hand_over: ["MAT-DN-1"] });
		await scanTracking(frm, "TRACK-1");
		await scanPart(frm, NUT);
		expect(show_alert).toHaveBeenCalledWith({
			message: "Done. STO-PICK-1 is submitted. Delivery Note MAT-DN-1 waits for Hand over. Scan the next sheet.",
			indicator: "green",
		});
	});

	it("names both the submitted notes and the notes that wait for Hand over", async () => {
		const frm = pick_list({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		server.override[FINISH] = () => ({
			pick_list: "STO-PICK-1",
			delivery_notes: ["MAT-DN-1", "MAT-DN-2"],
			hand_over: ["MAT-DN-2"],
		});
		await scanTracking(frm, "TRACK-1");
		await scanPart(frm, NUT);
		expect(show_alert).toHaveBeenCalledWith({
			message:
				"Done. STO-PICK-1 and Delivery Note MAT-DN-1 are submitted. Delivery Note MAT-DN-2 waits for Hand over. Scan the next sheet.",
			indicator: "green",
		});
	});

	// The server reads the list as saved: Pick Manually and the carrier are on the form until it is saved.
	it("saves a form with changes before the server finishes it", async () => {
		const frm = pick_list({}, [line("BOLT", 1, 1), line("NUT", 1)], { dirty: true });
		serverTakes(frm);
		frm.save = vi.fn(() => {
			expect(finishes()).toEqual([]);
			return Promise.resolve();
		});
		await scanTracking(frm, "TRACK-1");
		await scanPart(frm, NUT);
		expect(frm.save).toHaveBeenCalledTimes(1);
		expect(finishes()).toHaveLength(1);
	});

	it("says why, in red, when the server refuses, and does not say it is done", async () => {
		const frm = pick_list({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		server.override[FINISH] = () => {
			throw new Refusal("Could not make the Delivery Note: no stock.<br>Nothing was submitted.");
		};
		await scanTracking(frm, "TRACK-1");
		await scanPart(frm, NUT);
		expect(show_alert).toHaveBeenCalledWith({
			message: "Could not make the Delivery Note: no stock.<br>Nothing was submitted.",
			indicator: "red",
		});
		expect(show_alert).not.toHaveBeenCalledWith(expect.objectContaining({ message: expect.stringContaining("Done.") }));
		expect(frm.reload_doc).not.toHaveBeenCalled();
	});
});

describe("where the cursor goes on a Pick List", () => {
	it("moves to Scan Tracking after the last part, while tracking is missing", async () => {
		const frm = pick_list({}, [line("BOLT", 1, 1), line("NUT", 1)]);
		serverTakes(frm);
		await scanPart(frm, NUT);
		expect(focused(frm, "ship_queue_scan_tracking")).toBe(1);
	});

	it("opens a list in Scan Tracking when the server says every part is picked", async () => {
		const frm = pick_list({}, [line("BOLT", 1, 1)]);
		handlers(frm).refresh(frm);
		await settle();
		expect(server.calls).toEqual([{ method: STILL_SHORT, args: { doctype: "Pick List", name: "STO-PICK-1" } }]);
		expect(focused(frm, "ship_queue_scan_tracking")).toBe(1);
	});
});
