import { describe, expect, it } from "vitest";
import { moveToPaper, normalizeTurn, pdfRotation, regionToView, toPaper, toView, turnedPage, turnTransform } from "../turn.js";

// A page 100 wide and 200 tall. Turned a quarter it is 200 wide and 100 tall. The same numbers as test_orientation.py, which
// works the import's way back by hand: the box (150, 10, 20, 6) of the page turned 90 is the box (10, 30, 6, 20) of the page,
// and of the page turned 270 it is the box (84, 150, 6, 20).
const paper = { width: 100, height: 200 };

// What an SVG `matrix(a b c d e f)` does to a point.
function apply(transform, [x, y]) {
	const [a, b, c, d, e, f] = transform.match(/-?\d+(\.\d+)?/g).map(Number);
	return [a * x + c * y + e, b * x + d * y + f];
}

describe("toView", () => {
	it("puts the page's top left corner at the top right of a page turned a quarter clockwise", () => {
		expect(toView(90, paper)(0, 0)).toEqual([200, 0]);
		expect(toView(90, paper)(10, 30)).toEqual([170, 10]);
	});

	it("puts the page's top left corner at the bottom left of a page turned a quarter anticlockwise", () => {
		expect(toView(270, paper)(0, 0)).toEqual([0, 100]);
		expect(toView(270, paper)(84, 150)).toEqual([150, 16]);
	});

	it("puts the page's top left corner at the bottom right of a page turned upside down", () => {
		expect(toView(180, paper)(0, 0)).toEqual([100, 200]);
		expect(toView(180, paper)(10, 30)).toEqual([90, 170]);
	});

	it("leaves a page that is not turned as it is", () => {
		expect(toView(0, paper)(10, 30)).toEqual([10, 30]);
	});
});

describe("toPaper", () => {
	it("is the way back of toView for each turn", () => {
		for (const turn of [0, 90, 180, 270]) {
			const there = toView(turn, paper)(10, 30);
			expect(toPaper(turn, paper)(...there)).toEqual([10, 30]);
		}
	});

	it("puts a point of the page turned 90 back as the import does", () => {
		expect(toPaper(90, paper)(150, 10)).toEqual([10, 50]);
		expect(toPaper(270, paper)(150, 10)).toEqual([90, 150]);
	});
});

describe("turnedPage", () => {
	it("swaps the width and height for a quarter turn only", () => {
		expect(turnedPage(90, paper)).toEqual({ width: 200, height: 100 });
		expect(turnedPage(270, paper)).toEqual({ width: 200, height: 100 });
		expect(turnedPage(180, paper)).toEqual(paper);
		expect(turnedPage(0, paper)).toEqual(paper);
	});
});

describe("regionToView", () => {
	it("is the box of the page turned, with the corners in order", () => {
		const region = { x0: 10, y0: 30, x1: 16, y1: 50 };
		expect(regionToView(90, paper, region)).toEqual({ x0: 150, y0: 10, x1: 170, y1: 16 });
		expect(regionToView(0, paper, region)).toEqual(region);
	});

	it("is the same region as the box of the import's way back, for the page turned 270", () => {
		expect(regionToView(270, paper, { x0: 84, y0: 150, x1: 90, y1: 170 })).toEqual({ x0: 150, y0: 10, x1: 170, y1: 16 });
	});
});

describe("turnTransform", () => {
	it("is the same turn as toView, as an SVG matrix", () => {
		for (const turn of [90, 180, 270]) {
			expect(apply(turnTransform(turn, paper), [10, 30])).toEqual(toView(turn, paper)(10, 30));
			expect(apply(turnTransform(turn, paper), [100, 200])).toEqual(toView(turn, paper)(100, 200));
		}
	});

	it("is no transform for a page that is not turned", () => {
		expect(turnTransform(0, paper)).toBe("");
	});
});

describe("normalizeTurn", () => {
	it("takes a turn as a number or as the text of a form field", () => {
		expect(normalizeTurn(90)).toBe(90);
		expect(normalizeTurn("270")).toBe(270);
	});

	it("takes anything else as no turn", () => {
		expect(normalizeTurn("")).toBe(0);
		expect(normalizeTurn(null)).toBe(0);
		expect(normalizeTurn(undefined)).toBe(0);
		expect(normalizeTurn(45)).toBe(0);
	});
});

describe("pdfRotation", () => {
	it("adds the turn to the rotation the PDF page has", () => {
		expect(pdfRotation(0, 90)).toBe(90);
		expect(pdfRotation(90, 270)).toBe(0);
		expect(pdfRotation(270, 180)).toBe(90);
	});
});

describe("moveToPaper", () => {
	// A move of 2 right and 1 down on the screen, worked by hand for each turn: on a page turned a quarter clockwise the
	// screen's right is up the page and the screen's down is right on the page, so 2 right is y - 2 and 1 down is x + 1;
	// upside down both go the other way.
	it("gives the page move for a move on the turned page", () => {
		expect(moveToPaper(0, 2, 1)).toEqual([2, 1]);
		expect(moveToPaper(90, 2, 1)).toEqual([1, -2]);
		expect(moveToPaper(180, 2, 1)).toEqual([-2, -1]);
		expect(moveToPaper(270, 2, 1)).toEqual([-1, 2]);
	});

	it("is the move toPaper makes between two points of the turned page", () => {
		for (const turn of [0, 90, 180, 270]) {
			const back = toPaper(turn, paper);
			const [ax, ay] = back(10, 30);
			const [bx, by] = back(13, 25);
			expect(moveToPaper(turn, 3, -5)).toEqual([bx - ax, by - ay]);
		}
	});
});
