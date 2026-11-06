import { describe, expect, it } from "vitest";
import { eventKey, timelineRows } from "./timeline.js";

const t = (text) => text;
const formatDate = (iso) => `d:${iso}`;

const EVENTS = [
	{ when: "2026-10-22T09:00:00", kind: "Issue", doctype: "Issue", name: "ISS-2", serial_no: null },
	{ when: "2026-10-22", kind: "Warranty Claim", doctype: "Warranty Claim", name: "WC-1", serial_no: "F85-JA-0001" },
	{ when: "2026-10-21", kind: "Issue", doctype: "Issue", name: "ISS-1", serial_no: "F85-JA-0001" },
	{ when: "2026-07-26", kind: "Installed", doctype: null, name: null, serial_no: "F85-JA-0001" },
];

describe("timelineRows", () => {
	const rows = timelineRows(EVENTS, "2026-10-22", t, formatDate);

	it("puts a heading before the first event of each day, whether the server gave a day or a time", () => {
		expect(rows.map((row) => (row.event ? row.event.name || row.event.kind : row.label))).toEqual([
			"Today",
			"ISS-2",
			"WC-1",
			"d:2026-10-21",
			"ISS-1",
			"d:2026-07-26",
			"Installed",
		]);
	});

	it("gives each row a key of its own, though two events name the same document", () => {
		const twins = timelineRows([EVENTS[2], { ...EVENTS[2] }], "2026-10-22", t, formatDate);
		expect(new Set(twins.map((row) => row.key)).size).toBe(3);
	});

	it("has no rows for no events", () => {
		expect(timelineRows([], "2026-10-22", t, formatDate)).toEqual([]);
	});
});

describe("eventKey", () => {
	it("tells two events of the same document and day apart by their detail", () => {
		expect(eventKey({ ...EVENTS[2], detail: "A" })).not.toBe(eventKey({ ...EVENTS[2], detail: "B" }));
	});
});
