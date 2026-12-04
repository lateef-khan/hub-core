import { describe, expect, it } from "vitest";

import { NO_VALUE, OTHER, RESULT, breakdown } from "./breakdown.js";

const COLORS = ["c0", "c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9"];

// Two days of a mail job's items, by the item's outcome: what duck.js `itemsPerPeriod` gives.
const ROWS = [
	{ period: "2026-12-02", bucket: "drafted", n: 3 },
	{ period: "2026-12-02", bucket: "skipped", n: 1 },
	{ period: "2026-12-02", bucket: NO_VALUE, n: 2 },
	{ period: "2026-12-03", bucket: "drafted", n: 2 },
	{ period: "2026-12-03", bucket: "skipped", n: 2 },
	{ period: "2026-12-03", bucket: "escalated", n: 1 },
	{ period: "2026-12-04", bucket: null, n: null },
];

describe("an item breakdown", () => {
	it("stacks each day's items by value, most items first, with (no value) last in grey", () => {
		const shown = breakdown(ROWS, { field: "acme.mail.outcome", colors: COLORS, grey: "grey" });

		expect(shown.series.map(({ value, label, color, items }) => [value, label, color, items])).toEqual([
			["drafted", "drafted", "c0", 5],
			["skipped", "skipped", "c1", 3],
			["escalated", "escalated", "c2", 1],
			[NO_VALUE, "(no value)", "grey", 2],
		]);
		expect(shown.total).toBe(11);
		expect(shown.data).toEqual([
			{ period: "2026-12-02", s0: 3, s1: 1, s2: 0, s3: 2 },
			{ period: "2026-12-03", s0: 2, s1: 2, s2: 1, s3: 0 },
			{ period: "2026-12-04", s0: 0, s1: 0, s2: 0, s3: 0 },
		]);
	});

	it("puts a view's values first, in its order, with its labels and colors", () => {
		const values = [
			{ value: "skipped", label: "AI Skipped", color: "#c98c28" },
			{ value: "drafted", label: "AI Draft", color: null },
			{ value: "never_seen", label: "Not in the range", color: null },
		];

		const shown = breakdown(ROWS, { field: "acme.mail.outcome", values, colors: COLORS, grey: "grey" });

		expect(shown.series.map(({ value, label, color }) => [value, label, color])).toEqual([
			["skipped", "AI Skipped", "#c98c28"],
			["drafted", "AI Draft", "c1"],
			["escalated", "escalated", "c2"],
			[NO_VALUE, "(no value)", "grey"],
		]);
	});

	it("gives Other the ninth color, after the eight values", () => {
		const rows = [
			...["a", "b", "c", "d", "e", "f", "g", "h"].map((bucket, index) => ({ period: "2026-12-03", bucket, n: 20 - index })),
			{ period: "2026-12-03", bucket: OTHER, n: 40 },
		];

		const shown = breakdown(rows, { field: "acme.mail.mailbox", colors: COLORS, grey: "grey" });

		expect(shown.series.map(({ value, color }) => [value, color]).slice(-2)).toEqual([
			["h", "c7"],
			[OTHER, "c8"],
		]);
		expect(shown.series.at(-1).label).toBe("Other");
	});

	it("names the item's result OK or Failed, Failed in the palette's red", () => {
		const rows = [
			{ period: "2026-12-03", bucket: "ok", n: 9 },
			{ period: "2026-12-03", bucket: "failed", n: 1 },
		];

		expect(breakdown(rows, { field: RESULT, colors: COLORS, grey: "grey" }).series.map(({ label, color }) => [label, color])).toEqual([
			["OK", "c0"],
			["Failed", "c8"],
		]);
	});
});
