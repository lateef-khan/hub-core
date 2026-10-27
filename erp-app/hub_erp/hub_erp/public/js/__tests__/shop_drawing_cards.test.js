import { describe, expect, it } from "vitest";
import { runDeskScript } from "./desk_script.js";

const { layout, shouldNudge, nudgeOffset, cardAt } = runDeskScript("shop_drawing_cards.js").hub_erp.shop.drawing_cards;

describe("the drawing cards above the product list", () => {
	it("are nothing with no drawing, one card for one finished good, and a carousel from two", () => {
		expect([0, 1, 2, 5].map(layout)).toEqual(["none", "single", "carousel", "carousel"]);
	});
});

describe("the hint the first time the row becomes a carousel", () => {
	const first = { was: "single", now: "carousel", seen: false, reducedMotion: false };

	it("plays when a second finished good with a drawing is picked", () => {
		expect(shouldNudge(first)).toBe(true);
		expect(shouldNudge({ ...first, was: "none" })).toBe(true);
	});

	it("does not play again while the row stays a carousel", () => {
		expect(shouldNudge({ ...first, was: "carousel" })).toBe(false);
	});

	it("plays once a visit", () => {
		expect(shouldNudge({ ...first, seen: true })).toBe(false);
	});

	it("does not play when the browser asks for reduced motion", () => {
		expect(shouldNudge({ ...first, reducedMotion: true })).toBe(false);
	});

	it("does not play for one card", () => {
		expect(shouldNudge({ ...first, now: "single" })).toBe(false);
	});

	it("goes half a card to the left, stops, and comes back in 1.2 s", () => {
		const half = 160;
		expect(nudgeOffset(0, half)).toBe(0);
		expect(nudgeOffset(225, half)).toBeCloseTo(140, 10); // halfway out: ease-out-cubic(0.5) = 0.875
		expect(nudgeOffset(450, half)).toBe(half);
		expect(nudgeOffset(640, half)).toBe(half); // the stop
		expect(nudgeOffset(925, half)).toBeCloseTo(80, 10); // halfway back: ease-in-out-cubic(0.5) = 0.5
		expect(nudgeOffset(1200, half)).toBe(0);
		expect(nudgeOffset(-10, half)).toBe(0);
		expect(nudgeOffset(5000, half)).toBe(0);
	});
});

describe("cardAt: the card a scrolled row shows", () => {
	it("is the nearest card, within the row", () => {
		expect(cardAt(0, 332, 3)).toBe(0);
		expect(cardAt(340, 332, 3)).toBe(1);
		expect(cardAt(5000, 332, 3)).toBe(2);
		expect(cardAt(-20, 332, 3)).toBe(0);
	});
});
