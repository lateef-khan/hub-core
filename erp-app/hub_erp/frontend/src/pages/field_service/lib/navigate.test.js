// License: MIT
// The expected links are the documented forms:
// - Android: `geo:0,0?q=lat,lng(label)` and `geo:0,0?q=<address>`, every string encoded
//   (https://developer.android.com/guide/components/intents-common#Maps).
// - Apple: `https://maps.apple.com/directions?destination=<address or coordinates>`
//   (https://developer.apple.com/documentation/mapkit/unified-map-urls).
// - Desktop: Google's directions URL (https://developers.google.com/maps/documentation/urls/get-started), which the server
//   sends as `maps_url`.
// The browser names are the documented ones: Chrome's reduced User-Agent strings
// (https://www.chromium.org/updates/ua-reduction/) and Safari's on iOS and macOS.
import { describe, expect, it } from "vitest";

import { navigateLink, platformOf } from "./navigate.js";

const GOOGLE = "https://www.google.com/maps/dir/?api=1&destination=1st%20%26%20Pike%2C%20Seattle";
const PLACED = { lat: 47.6097, lng: -122.3422, label: "Pike Place", address: "1st & Pike, Seattle", maps_url: GOOGLE };
const UNPLACED = { lat: null, lng: null, label: "Pike Place", address: "1st & Pike, Seattle", maps_url: GOOGLE };

describe("platformOf", () => {
	it.each([
		["Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36", "android"],
		["Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1", "apple"],
		// An iPad on iPadOS 13 or later asks for the desktop site, so it names itself a Mac.
		["Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15", "apple"],
		["Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36", "desktop"],
		["Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36", "desktop"],
	])("names %s as %s", (userAgent, platform) => {
		expect(platformOf(userAgent)).toBe(platform);
	});
});

describe("navigateLink", () => {
	it("opens the point with its label in the phone's own map app on Android", () => {
		expect(navigateLink("android", PLACED)).toEqual({ url: "geo:0,0?q=47.6097,-122.3422(Pike%20Place)", newTab: false });
	});

	it("opens the address on Android when the job has no point", () => {
		expect(navigateLink("android", UNPLACED)).toEqual({ url: "geo:0,0?q=1st%20%26%20Pike%2C%20Seattle", newTab: false });
	});

	it("keeps a bracket in the label from ending the label of the Android link", () => {
		const link = navigateLink("android", { ...PLACED, label: "Pike (north) Place" });

		expect(link.url).toBe("geo:0,0?q=47.6097,-122.3422(Pike%20%28north%29%20Place)");
	});

	it("opens Apple's directions to the point on an iPhone, iPad or Mac", () => {
		expect(navigateLink("apple", PLACED)).toEqual({ url: "https://maps.apple.com/directions?destination=47.6097,-122.3422", newTab: false });
	});

	it("opens Apple's directions to the address when the job has no point", () => {
		expect(navigateLink("apple", UNPLACED).url).toBe("https://maps.apple.com/directions?destination=1st%20%26%20Pike%2C%20Seattle");
	});

	it("opens the web directions in a new tab on any other computer", () => {
		expect(navigateLink("desktop", PLACED)).toEqual({ url: GOOGLE, newTab: true });
	});

	it("has no link for a job with no point and no address", () => {
		expect(navigateLink("android", { lat: null, lng: null, label: null, address: null, maps_url: null })).toBeNull();
	});
});
