import { describe, expect, it } from "vitest";
import { DEFAULT_PAGE_SIZE, LOOKAHEAD_ROWS, needsNextPage, nextPageParam, pageSizeFor, showsBusyLine } from "../paging.js";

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

describe("pageSizeFor", () => {
	it("takes the user's size", () => {
		expect(pageSizeFor(250, 500)).toBe(250);
		expect(pageSizeFor("250", 500)).toBe(250);
	});

	it("cuts the size to the site's limit", () => {
		expect(pageSizeFor(5000, 500)).toBe(500);
	});

	it("falls back to the default for nothing or nonsense, still cut to the limit", () => {
		expect(pageSizeFor(undefined, 2000)).toBe(DEFAULT_PAGE_SIZE);
		expect(pageSizeFor(0, 2000)).toBe(DEFAULT_PAGE_SIZE);
		expect(pageSizeFor("abc", 2000)).toBe(DEFAULT_PAGE_SIZE);
		expect(pageSizeFor(undefined, 50)).toBe(50);
	});

	it("takes any size while the limit is not known yet", () => {
		expect(pageSizeFor(5000, undefined)).toBe(5000);
	});
});

describe("showsBusyLine", () => {
	it("shows while the first rows or a new filter load", () => {
		expect(showsBusyLine(true, false)).toBe(true);
	});

	it("stays hidden while the next page loads, so the grid keeps its place", () => {
		expect(showsBusyLine(true, true)).toBe(false);
	});

	it("stays hidden when nothing loads", () => {
		expect(showsBusyLine(false, false)).toBe(false);
	});
});
