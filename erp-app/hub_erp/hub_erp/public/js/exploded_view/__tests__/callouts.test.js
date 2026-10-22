import { describe, expect, it } from "vitest";
import { calloutKey, linesFor, tally, unusedNumbers } from "../callouts.js";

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

const callouts = { "2": [{ item_code: "A" }], "10": [{ item_code: "B" }], "11-3": [{ item_code: "C" }], "9": [{ item_code: "D" }] };

describe("linesFor", () => {
	it("gives the BOM lines of a number, and none for a number the BOM lacks", () => {
		expect(linesFor(callouts, " 11~3 ")).toEqual([{ item_code: "C" }]);
		expect(linesFor(callouts, "77")).toEqual([]);
		expect(linesFor(undefined, "2")).toEqual([]);
	});
});

describe("unusedNumbers", () => {
	it("lists the BOM numbers no spot has, in number order", () => {
		const spots = [{ callout_number: "2" }, { callout_number: "9" }, { callout_number: "2" }];
		expect(unusedNumbers(callouts, spots)).toEqual(["10", "11-3"]);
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
