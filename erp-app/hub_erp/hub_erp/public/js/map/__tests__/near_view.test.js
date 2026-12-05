// License: MIT
// The box the map zooms to around a searched place. The points are worked by hand at latitude 40, where a degree of
// latitude is about 111.2 km and a degree of longitude about 85.2 km (111.2 × cos 40°).
import { describe, expect, it } from "vitest";

import { nearBounds } from "../near_view.js";

const ORIGIN = { lat: 40, lng: -83 };

function expectBounds(bounds, [[south, west], [north, east]]) {
	expect(bounds[0][0]).toBeCloseTo(south, 9);
	expect(bounds[0][1]).toBeCloseTo(west, 9);
	expect(bounds[1][0]).toBeCloseTo(north, 9);
	expect(bounds[1][1]).toBeCloseTo(east, 9);
}

describe("nearBounds", () => {
	it("centres the box on the place and makes it just big enough for the nearest points", () => {
		const north = { lat: 40.01, lng: -83 }; // 1.1 km
		const east = { lat: 40, lng: -82.97 }; // 2.6 km
		const far = { lat: 40.1, lng: -83.1 }; // 14 km

		expectBounds(nearBounds(ORIGIN, [far, north, east], 2), [
			[39.99, -83.03],
			[40.01, -82.97],
		]);
	});

	it("takes the nearest by distance, not by degrees: a degree of longitude is shorter than one of latitude", () => {
		const north = { lat: 40.02, lng: -83 }; // 2.22 km
		const east = { lat: 40, lng: -82.975 }; // 2.13 km

		expectBounds(nearBounds(ORIGIN, [north, east], 1), [
			[40, -83.025],
			[40, -82.975],
		]);
	});

	it("shows the nearest ten by default, and leaves out a point with no place", () => {
		// Eleven offices due north, 1 to 11 hundredths of a degree away, and one with no point.
		const offices = Array.from({ length: 11 }, (_, index) => ({ lat: 40 + (index + 1) / 100, lng: -83 }));
		const unplaced = { lat: null, lng: null };

		expectBounds(nearBounds(ORIGIN, [unplaced, ...offices.reverse()]), [
			[39.9, -83],
			[40.1, -83],
		]);
	});

	it("is the place alone when no other point has a place", () => {
		expectBounds(nearBounds(ORIGIN, [{ lat: null, lng: null }]), [
			[40, -83],
			[40, -83],
		]);
	});
});
