import { describe, expect, it } from "vitest";
import { dayGroups } from "./timeline.js";

const t = (text) => text;
const formatDate = (iso) => `d:${iso}`;

const EVENTS = [
	{ when: "2026-10-22T09:00:00", kind: "Issue", doctype: "Issue", name: "ISS-2", serial_no: null },
	{ when: "2026-10-22", kind: "Warranty Claim", doctype: "Warranty Claim", name: "WC-1", serial_no: "F85-JA-0001" },
	{ when: "2026-10-21", kind: "Issue", doctype: "Issue", name: "ISS-1", serial_no: "F85-JA-0001" },
	{ when: "2026-07-26", kind: "Installed", doctype: null, name: null, serial_no: "F85-JA-0001" },
];

describe("dayGroups", () => {
	const groups = dayGroups(EVENTS, "2026-10-22", t, formatDate);

	it("groups the events of one day, whether the server gave a day or a time", () => {
		expect(groups.map((group) => [group.label, group.events.length])).toEqual([
			["Today", 2],
			["d:2026-10-21", 1],
			["d:2026-07-26", 1],
		]);
	});

	it("keeps the order of the events, newest first", () => {
		expect(groups[0].events.map((event) => event.name)).toEqual(["ISS-2", "WC-1"]);
	});

	it("gives each event a key of its own, though two events name the same document", () => {
		const twins = dayGroups([EVENTS[2], { ...EVENTS[2] }], "2026-10-22", t, formatDate);
		expect(new Set(twins[0].events.map((event) => event.key)).size).toBe(2);
	});

	it("has no groups for no events", () => {
		expect(dayGroups([], "2026-10-22", t, formatDate)).toEqual([]);
	});
});
