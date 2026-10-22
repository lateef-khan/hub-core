import { describe, expect, it } from "vitest";
import { prepare } from "../hotspots.js";
import { buildIndex, normalise, search } from "../search.js";

const spot = (callout, code, name) => ({
	callout_number: callout,
	x: 0,
	y: 0,
	w: 1,
	h: 1,
	lines: code ? [{ item_code: code, item_name: name }] : [],
});

const { byCallout } = prepare({
	hotspots: [
		spot("100", "GT85-P100", "Cover"),
		spot("20", "GT85-P20", "Belt"),
		spot("21", "GT85-P21", "Drive motor"),
		spot("37", "GT85-P37", "Motor hood"),
		spot("11-3", "GT85-P11-3", "Console screw"),
		spot("11-3", "GT85-P11-3", "Console screw"),
		spot("2", null, null),
	],
});
const index = buildIndex(byCallout);
const callouts = (query) => search(index, query).map((entry) => entry.callout);

describe("search", () => {
	it("reads the drawing's 11~3 as 11-3", () => {
		expect(normalise(" 11~3 ")).toBe("11-3");
		expect(callouts("11~3")).toEqual(["11-3"]);
	});

	it("puts the exact callout before the callouts that only start with it", () => {
		expect(callouts("2")).toEqual(["2", "20", "21"]);
	});

	it("finds a part by name, in callout order", () => {
		expect(callouts("motor")).toEqual(["21", "37"]);
	});

	it("finds a part by its code, the exact code first", () => {
		expect(callouts("gt85-p21")).toEqual(["21"]);
	});

	it("counts the places a callout is drawn", () => {
		expect(search(index, "11-3")[0].places).toBe(2);
	});

	it("lists a callout that is not on the BOM, by its number", () => {
		expect(search(index, "2")[0]).toMatchObject({ callout: "2", code: "", name: "" });
	});

	it("is empty for no query and for no match", () => {
		expect(search(index, "  ")).toEqual([]);
		expect(search(index, "zzz")).toEqual([]);
	});

	it("sorts numbers as numbers: 11-3, 20, 21, 37, then 100", () => {
		expect(callouts("p")).toEqual(["11-3", "20", "21", "37", "100"]);
	});
});
