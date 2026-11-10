import { describe, expect, it } from "vitest";
import { LOOKAHEAD_ROWS, needsNextPage, nextPageParam } from "../paging.js";

describe("nextPageParam", () => {
	it("is the start the server named", () => {
		expect(nextPageParam({ rows: [], next_start: 100 })).toBe(100);
		expect(nextPageParam({ rows: [], next_start: 0 })).toBe(0);
	});

	it("is undefined on the last page", () => {
		expect(nextPageParam({ rows: [], next_start: null })).toBeUndefined();
	});
});

describe("needsNextPage", () => {
	const base = { lastDrawn: 0, rowCount: 100, hasNextPage: true, busy: false };

	it("waits while the last drawn row is far from the end", () => {
		expect(needsNextPage({ ...base, lastDrawn: 40 })).toBe(false);
	});

	it("asks when the last drawn row is within the look-ahead of the end", () => {
		expect(needsNextPage({ ...base, lastDrawn: 100 - LOOKAHEAD_ROWS })).toBe(true);
		expect(needsNextPage({ ...base, lastDrawn: 99 })).toBe(true);
	});

	it("asks sooner or later when the list names its own look-ahead (tall rows ask for a smaller number)", () => {
		expect(needsNextPage({ ...base, lastDrawn: 90, lookahead: 4 })).toBe(false);
		expect(needsNextPage({ ...base, lastDrawn: 96, lookahead: 4 })).toBe(true);
	});

	it("does not ask on the last page, or while a page is on the way", () => {
		expect(needsNextPage({ ...base, lastDrawn: 99, hasNextPage: false })).toBe(false);
		expect(needsNextPage({ ...base, lastDrawn: 99, busy: true })).toBe(false);
	});

	it("asks at once when the loaded rows are too few to fill the screen", () => {
		expect(needsNextPage({ ...base, rowCount: 5, lastDrawn: 4 })).toBe(true);
	});

	it("does not ask again after a failed call until the user scrolls", () => {
		expect(needsNextPage({ ...base, lastDrawn: 99, failed: true })).toBe(false);
		expect(needsNextPage({ ...base, lastDrawn: 99, failed: true, scrolled: true })).toBe(true);
	});

	it("does not ask before anything is drawn", () => {
		expect(needsNextPage({ ...base, lastDrawn: -1 })).toBe(false);
	});
});
