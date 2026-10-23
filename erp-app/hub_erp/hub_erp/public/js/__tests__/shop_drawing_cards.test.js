import { describe, expect, it } from "vitest";
import { runDeskScript } from "./desk_script.js";

const { layout, shouldNudge, nudgeOffset, cardAt } = runDeskScript("shop_drawing_cards.js").hub_erp.shop.drawing_cards;

describe("the drawing cards above the product list", () => {
	it("are nothing with no drawing, one card for one machine, and a carousel from two", () => {
		expect([0, 1, 2, 5].map(layout)).toEqual(["none", "single", "carousel", "carousel"]);
	});
});

describe("the hint the first time the row becomes a carousel", () => {
	const first = { was: "single", now: "carousel", seen: false, reducedMotion: false };

	it("plays when a second machine with a drawing is picked", () => {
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

	it("goes half a card to the left and comes back", () => {
		const half = 160;
		expect(nudgeOffset(0, half)).toBe(0);
		expect(nudgeOffset(0.5, half)).toBe(half);
		expect(nudgeOffset(1, half)).toBeCloseTo(0, 10);
		expect(nudgeOffset(0.25, half)).toBeGreaterThan(0);
		expect(nudgeOffset(1.4, half)).toBeCloseTo(0, 10);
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
