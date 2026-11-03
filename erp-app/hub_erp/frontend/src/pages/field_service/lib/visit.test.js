import { describe, expect, it } from "vitest";

import { clock, completionArguments, coverageChips, dayLabel, hoursLabel, parseServerDateTime, timeWindow } from "./visit.js";

const plain = (text) => text.replace(/\s/g, " ");

describe("parseServerDateTime", () => {
	it("reads the site's wall clock as the browser's own, so the hour does not move", () => {
		const date = parseServerDateTime("2026-10-24 03:15:50.733343");
		expect([date.getFullYear(), date.getMonth(), date.getDate(), date.getHours(), date.getMinutes()]).toEqual([2026, 9, 24, 3, 15]);
	});

	it("reads a day with no time as midnight, and nothing as nothing", () => {
		expect(parseServerDateTime("2026-10-24").getHours()).toBe(0);
		expect(parseServerDateTime(null)).toBeNull();
		expect(parseServerDateTime("not a date")).toBeNull();
	});
});

describe("timeWindow", () => {
	const options = { locale: "en-US" };

	it("shows the planned start and end", () => {
		expect(plain(timeWindow("2026-10-22 09:00:00", "2026-10-22 11:30:00", options))).toBe("9:00 AM - 11:30 AM");
	});

	it("puts the day in front for a group that is not today", () => {
		expect(plain(timeWindow("2026-10-24 13:00:00", "2026-10-24 15:00:00", { ...options, withDay: true }))).toBe("Sat, Oct 24, 1:00 PM - 3:00 PM");
	});

	it("shows only the start of a visit with no end, or with an end that is not after it", () => {
		expect(plain(timeWindow("2026-10-22 09:00:00", null, options))).toBe("9:00 AM");
		expect(plain(timeWindow("2026-10-22 09:00:00", "2026-10-22 09:00:00", options))).toBe("9:00 AM");
	});

	it("names the day of an end that falls on another day", () => {
		expect(plain(timeWindow("2026-10-22 22:00:00", "2026-10-23 02:00:00", options))).toBe("10:00 PM - Fri, Oct 23 2:00 AM");
	});

	it("shows only the day, not 12:00 AM, for a visit planned on a day with no time", () => {
		expect(plain(timeWindow("2026-10-24 00:00:00", null, { ...options, withDay: true }))).toBe("Sat, Oct 24");
		expect(timeWindow("2026-10-22 00:00:00", null, options)).toBe("");
		expect(plain(timeWindow("2026-10-22 00:00:00", "2026-10-22 02:00:00", options))).toBe("12:00 AM - 2:00 AM");
	});

	it("is empty for a visit with no start", () => {
		expect(timeWindow(null, null)).toBe("");
	});
});

describe("coverageChips", () => {
	it("says covered in green and not covered in gray, for each component", () => {
		const components = [
			{ component: "Frame", covered: 1, covered_until: "2028-07-22", lifetime: 0 },
			{ component: "Motor", covered: 0, covered_until: "2026-01-01", lifetime: 0 },
		];
		expect(coverageChips({ components })).toEqual([
			{ label: "Frame covered", theme: "green" },
			{ label: "Motor not covered", theme: "gray" },
		]);
	});

	it("has no chip for a visit with no claim, whose coverage is null, or a unit with none", () => {
		expect(coverageChips({ components: null })).toEqual([]);
		expect(coverageChips({ components: [] })).toEqual([]);
		expect(coverageChips({})).toEqual([]);
	});
});

describe("clock and hoursLabel", () => {
	it("writes the timer as hours, minutes and seconds", () => {
		expect(clock(0)).toBe("0:00:00");
		expect(clock(65_000)).toBe("0:01:05");
		expect(clock(3_725_000)).toBe("1:02:05");
	});

	it("does not go below zero when the phone's clock is set back", () => {
		expect(clock(-5000)).toBe("0:00:00");
	});

	it("writes hours the way a technician says them", () => {
		expect(hoursLabel(2)).toBe("2 h");
		expect(hoursLabel(1.5)).toBe("1.5 h");
		expect(hoursLabel(0.054135)).toBe("0.05 h");
		expect(hoursLabel(undefined)).toBe("0 h");
	});
});

describe("completionArguments", () => {
	it("names the Task and gives the fields the Task form writes", () => {
		expect(
			completionArguments({ name: "TASK-1" }, { completionStatus: "Fully Completed", workDone: "Belt", signedBy: "Jane", signature: "data:image/png;base64,AA" }),
		).toEqual({ task: "TASK-1", completion_status: "Fully Completed", work_done: "Belt", signed_by: "Jane", signature: "data:image/png;base64,AA" });
	});

	it("sends no signature when the pad is empty", () => {
		const args = completionArguments({ name: "TASK-1" }, { completionStatus: "Partially Completed", workDone: "", signedBy: "", signature: "" });
		expect(args.signature).toBeUndefined();
	});
});

describe("dayLabel", () => {
	it("is the day a job was finished, from the server's date or date and time", () => {
		expect(dayLabel("2026-10-21", "en-US")).toBe("Oct 21, 2026");
		expect(dayLabel("2026-10-21 16:30:00", "en-US")).toBe("Oct 21, 2026");
	});

	it("is empty when there is no date", () => {
		expect(dayLabel(null)).toBe("");
		expect(dayLabel("")).toBe("");
	});
});
