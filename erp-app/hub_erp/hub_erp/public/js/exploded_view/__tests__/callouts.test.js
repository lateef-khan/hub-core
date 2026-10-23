import { describe, expect, it } from "vitest";
import { calloutKey, linesFor, matchKey, tally, unusedNumbers } from "../callouts.js";

describe("calloutKey", () => {
	it("is the number as text with no spaces around it, as the server compares it", () => {
		expect(calloutKey(" 95 ")).toBe("95");
		expect(calloutKey(95)).toBe("95");
		expect(calloutKey(null)).toBe("");
		expect(calloutKey(undefined)).toBe("");
	});

	it("reads a tilde as a dash, as the import does", () => {
		expect(calloutKey("11~3")).toBe("11-3");
	});
});

describe("matchKey", () => {
	it("reads the BOM's 43~01 as the drawing's 43-1", () => {
		expect(matchKey("43~01")).toBe("43-1");
		expect(matchKey("43-1")).toBe("43-1");
	});

	it("drops leading zeros but keeps a zero, and keeps the letter of 51L and 51R", () => {
		expect(["007", "0", "10", "051L", "51R"].map(matchKey)).toEqual(["7", "0", "10", "51L", "51R"]);
	});
});

const callouts = { "2": [{ item_code: "A" }], "10": [{ item_code: "B" }], "11-3": [{ item_code: "C" }], "9": [{ item_code: "D" }] };

describe("linesFor", () => {
	it("gives the BOM lines of a number, and none for a number the BOM lacks", () => {
		expect(linesFor(callouts, " 11~3 ")).toEqual([{ item_code: "C" }]);
		expect(linesFor(callouts, "77")).toEqual([]);
		expect(linesFor(undefined, "2")).toEqual([]);
	});

	it("matches a BOM number written with a tilde and a leading zero, and keeps 51L apart from 51", () => {
		const bom = { "43~01": [{ item_code: "SPRING" }], "51L": [{ item_code: "LEFT" }], "51": [{ item_code: "PLAIN" }] };
		expect(linesFor(bom, "43-1")).toEqual([{ item_code: "SPRING" }]);
		expect(linesFor(bom, "51L")).toEqual([{ item_code: "LEFT" }]);
		expect(linesFor(bom, "51")).toEqual([{ item_code: "PLAIN" }]);
		expect(linesFor(bom, "")).toEqual([]);
	});
});

describe("unusedNumbers", () => {
	it("lists the BOM numbers no spot has, in number order", () => {
		const spots = [{ callout_number: "2" }, { callout_number: "9" }, { callout_number: "2" }];
		expect(unusedNumbers(callouts, spots)).toEqual(["10", "11-3"]);
	});

	it("lists a BOM number as the BOM writes it, and not once a spot matches it", () => {
		const bom = { "43~01": [{ item_code: "SPRING" }], "44": [{ item_code: "CLIP" }] };
		expect(unusedNumbers(bom, [])).toEqual(["43~01", "44"]);
		expect(unusedNumbers(bom, [{ callout_number: "43-1" }])).toEqual(["44"]);
	});
});

describe("tally", () => {
	it("counts the spots, the unchecked, the empty and those whose number no BOM line has", () => {
		const spots = [
			{ callout_number: "2", checked: 1 },
			{ callout_number: "77", checked: 0 },
			{ callout_number: "", checked: 0 },
			{ callout_number: "10", checked: 0 },
		];
		expect(tally(spots, callouts)).toEqual({ total: 4, unchecked: 3, empty: 1, unmatched: 1 });
	});
});
