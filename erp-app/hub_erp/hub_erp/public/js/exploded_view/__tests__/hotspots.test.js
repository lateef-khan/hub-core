import { describe, expect, it } from "vitest";
import { neighbour, prepare, regionOf } from "../hotspots.js";

const row = (callout, x, extra = {}) => ({ callout_number: callout, x, y: 10, w: 6, h: 4, anchors: null, lines: [], ...extra });

describe("regionOf", () => {
	it("is the box when there is no leader end", () => {
		expect(regionOf({ x: 10, y: 20, w: 6, h: 4 })).toEqual({ x0: 10, y0: 20, x1: 16, y1: 24 });
	});

	it("grows to take in every leader end", () => {
		const region = regionOf({ x: 10, y: 20, w: 6, h: 4, anchors: [[2, 30], [40, 18]] });
		expect(region).toEqual({ x0: 2, y0: 18, x1: 40, y1: 30 });
	});
});

describe("prepare", () => {
	it("keeps the hotspots in order and groups the places of one callout in the order they are drawn", () => {
		const { hotspots, byCallout } = prepare({ hotspots: [row("95", 1), row("7", 2), row("95", 3)] });
		expect(hotspots.map((spot) => spot.index)).toEqual([0, 1, 2]);
		expect([...byCallout.keys()]).toEqual(["95", "7"]);
		expect(byCallout.get("95").map((spot) => spot.box.x)).toEqual([1, 3]);
	});

	it("keeps a hotspot with no box in its place but out of the places of its callout", () => {
		const { hotspots, byCallout } = prepare({ hotspots: [row("95", 1), row("95", undefined)] });
		expect(hotspots.map((spot) => spot.index)).toEqual([0, 1]);
		expect(byCallout.get("95")).toEqual([hotspots[0]]);
	});

	it("gives a hotspot with no anchors or lines empty lists", () => {
		const { hotspots } = prepare({ hotspots: [{ callout_number: "1", x: 0, y: 0, w: 1, h: 1 }] });
		expect(hotspots[0].anchors).toEqual([]);
		expect(hotspots[0].lines).toEqual([]);
	});
});

describe("neighbour", () => {
	it("steps to the next and previous place of a callout and wraps round", () => {
		const { hotspots, byCallout } = prepare({ hotspots: [row("95", 1), row("95", 2), row("95", 3)] });
		const [first, second, third] = hotspots;
		expect(neighbour(byCallout, first, 1)).toBe(second);
		expect(neighbour(byCallout, third, 1)).toBe(first);
		expect(neighbour(byCallout, first, -1)).toBe(third);
	});
});
