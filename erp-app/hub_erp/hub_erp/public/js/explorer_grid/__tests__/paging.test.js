import { describe, expect, it } from "vitest";
import { DEFAULT_PAGE_SIZE, pageSizeFor } from "../paging.js";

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
