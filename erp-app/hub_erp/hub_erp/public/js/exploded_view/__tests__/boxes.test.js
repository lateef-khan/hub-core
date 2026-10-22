import { describe, expect, it } from "vitest";
import { boxAround, boxFromPoints, clampBox, contains, handleAt, handlePoints, MIN_SIZE, moveBox, resizeBox, typicalSize } from "../boxes.js";

const page = { width: 842, height: 595 };
const box = { x: 10, y: 20, w: 30, h: 40 };

describe("moveBox", () => {
	it("moves by the distance", () => {
		expect(moveBox(box, 5, -3, page)).toEqual({ x: 15, y: 17, w: 30, h: 40 });
	});

	it("stops at the page edges and keeps the size", () => {
		expect(moveBox(box, -50, -50, page)).toEqual({ x: 0, y: 0, w: 30, h: 40 });
		expect(moveBox(box, 2000, 2000, page)).toEqual({ x: 812, y: 555, w: 30, h: 40 });
	});

	it("rounds to hundredths of a point", () => {
		expect(moveBox(box, 0.123456, 0.987654, page)).toEqual({ x: 10.12, y: 20.99, w: 30, h: 40 });
	});
});

describe("resizeBox", () => {
	it("drags the south-east corner and leaves the north-west corner", () => {
		expect(resizeBox(box, "se", 5, -10, page)).toEqual({ x: 10, y: 20, w: 35, h: 30 });
	});

	it("drags the north-west corner and leaves the south-east corner", () => {
		expect(resizeBox(box, "nw", 5, 5, page)).toEqual({ x: 15, y: 25, w: 25, h: 35 });
	});

	it("drags one edge: the other side of the box does not change", () => {
		expect(resizeBox(box, "e", 10, 99, page)).toEqual({ x: 10, y: 20, w: 40, h: 40 });
		expect(resizeBox(box, "n", 99, -5, page)).toEqual({ x: 10, y: 15, w: 30, h: 45 });
		expect(resizeBox(box, "w", -4, 99, page)).toEqual({ x: 6, y: 20, w: 34, h: 40 });
		expect(resizeBox(box, "s", 99, 6, page)).toEqual({ x: 10, y: 20, w: 30, h: 46 });
	});

	it("stops at the least size instead of turning inside out", () => {
		expect(resizeBox(box, "e", -100, 0, page)).toEqual({ x: 10, y: 20, w: MIN_SIZE, h: 40 });
		expect(resizeBox(box, "w", 100, 0, page)).toEqual({ x: 38, y: 20, w: MIN_SIZE, h: 40 });
		expect(resizeBox(box, "nw", 100, 100, page)).toEqual({ x: 38, y: 58, w: MIN_SIZE, h: MIN_SIZE });
	});

	it("stops at the page edge", () => {
		expect(resizeBox(box, "se", 5000, 5000, page)).toEqual({ x: 10, y: 20, w: 832, h: 575 });
		expect(resizeBox(box, "nw", -5000, -5000, page)).toEqual({ x: 0, y: 0, w: 40, h: 60 });
	});
});

describe("boxFromPoints and boxAround", () => {
	it("makes the same box whichever corner the drag starts at", () => {
		expect(boxFromPoints([50, 60], [30, 90], page)).toEqual({ x: 30, y: 60, w: 20, h: 30 });
		expect(boxFromPoints([30, 90], [50, 60], page)).toEqual({ x: 30, y: 60, w: 20, h: 30 });
	});

	it("keeps a tiny drag at the least size", () => {
		expect(boxFromPoints([30, 30], [30.5, 30.5], page)).toEqual({ x: 30, y: 30, w: MIN_SIZE, h: MIN_SIZE });
	});

	it("centres a box of a given size on a point and pulls it inside the page", () => {
		expect(boxAround([100, 100], { w: 8, h: 6 }, page)).toEqual({ x: 96, y: 97, w: 8, h: 6 });
		expect(boxAround([1, 1], { w: 8, h: 6 }, page)).toEqual({ x: 0, y: 0, w: 8, h: 6 });
	});
});

describe("clampBox", () => {
	it("never makes a box larger than the page", () => {
		expect(clampBox({ x: -5, y: -5, w: 9000, h: 9000 }, page)).toEqual({ x: 0, y: 0, w: 842, h: 595 });
	});
});

describe("typicalSize", () => {
	it("is the median width and height, so one odd box does not set it", () => {
		const boxes = [{ w: 6, h: 4 }, { w: 7, h: 5 }, { w: 300, h: 200 }];
		expect(typicalSize(boxes)).toEqual({ w: 7, h: 5 });
	});

	it("is the middle of the two middle values for an even count", () => {
		expect(typicalSize([{ w: 6, h: 4 }, { w: 8, h: 5 }])).toEqual({ w: 7, h: 4.5 });
	});

	it("is 8 by 6 points when there are no boxes", () => {
		expect(typicalSize([])).toEqual({ w: 8, h: 6 });
	});

	it("leaves out a row added in the grid, which has no box yet", () => {
		const empty = { x: undefined, y: undefined, w: undefined, h: undefined };
		expect(typicalSize([empty])).toEqual({ w: 8, h: 6 });
		expect(typicalSize([{ x: 0, y: 0, w: 6, h: 4 }, empty])).toEqual({ w: 6, h: 4 });
	});
});

describe("handleAt", () => {
	it("finds the corner within 9 screen pixels, which is 9 points at 1 pixel per point", () => {
		expect(handleAt(box, [12, 22], 1)).toBe("nw");
		expect(handleAt(box, [41, 59], 1)).toBe("se");
	});

	it("shrinks the reach in points as the camera zooms in", () => {
		expect(handleAt(box, [13, 20], 1)).toBe("nw");
		expect(handleAt(box, [13, 20], 9)).toBe(null);
	});

	it("finds an edge handle at the middle of the side", () => {
		expect(handleAt(box, [25, 20], 1)).toBe("n");
		expect(handleAt(box, [40, 40], 1)).toBe("e");
	});

	it("leaves the middle of a small box free to grab", () => {
		const small = { x: 100, y: 100, w: 6, h: 4 };
		expect(handleAt(small, [103, 102], 1)).toBe(null);
	});
});

describe("handlePoints and contains", () => {
	it("gives the eight points of a box", () => {
		const points = handlePoints(box);
		expect(points.nw).toEqual([10, 20]);
		expect(points.s).toEqual([25, 60]);
		expect(points.e).toEqual([40, 40]);
	});

	it("says whether a point is inside, edges included", () => {
		expect(contains(box, [10, 20])).toBe(true);
		expect(contains(box, [40.1, 30])).toBe(false);
	});
});
