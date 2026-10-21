import { describe, expect, it } from "vitest";
import { clamp, duration, ease, frame, limits, overview, toDrawing, zoomAt, zoomPath } from "../camera.js";

// An A3 landscape page in points, and a 1000 x 600 px stage. The whole drawing fits at the smaller of 1000/1190.55 and
// 600/841.89 = 0.71267 of a pixel per point, times the 0.96 the overview leaves free: 0.68416. Twelve times that is 8.2,
// under the 10 pixels per point the closest view always allows, so the closest is 10.
const page = { width: 1190.55, height: 841.89 };
const stage = { width: 1000, height: 600 };
const FIT = 0.684164;

describe("limits", () => {
	it("fits the whole drawing at the overview, and always lets the camera in to 10 pixels per point", () => {
		const { fit, max } = limits(stage, page);
		expect(fit).toBeCloseTo(FIT, 4);
		expect(max).toBe(10);
	});

	it("closes in to 12 times the overview when that is more than 10 pixels per point", () => {
		// A 100 x 100 pt drawing on a 4000 x 3000 stage fits at min(40, 30) * 0.96 = 28.8; 12 times that is 345.6.
		const { fit, max } = limits({ width: 4000, height: 3000 }, { width: 100, height: 100 });
		expect(fit).toBeCloseTo(28.8, 6);
		expect(max).toBeCloseTo(345.6, 6);
	});
});

describe("clamp", () => {
	it("centres a drawing that is smaller than the stage on both sides, wherever the drag put it", () => {
		const at = clamp({ cx: -900, cy: 5000, k: FIT }, stage, page);
		expect(at.cx).toBeCloseTo(595.275, 3);
		expect(at.cy).toBeCloseTo(420.945, 3);
	});

	it("keeps the stage within 40 pixels of the paper when zoomed in", () => {
		// At 2 px per point the stage shows 500 x 300 points: half is 250. The centre may go 40 / 2 = 20 points past the
		// edge of the paper: from 250 - 20 to 1190.55 - 250 + 20.
		expect(clamp({ cx: -500, cy: 420, k: 2 }, stage, page).cx).toBe(230);
		expect(clamp({ cx: 5000, cy: 420, k: 2 }, stage, page).cx).toBeCloseTo(960.55, 3);
		expect(clamp({ cx: 600, cy: -50, k: 2 }, stage, page).cy).toBe(130);
	});

	it("keeps the scale between the overview and the closest", () => {
		expect(clamp({ cx: 600, cy: 420, k: 0.01 }, stage, page).k).toBeCloseTo(FIT, 4);
		expect(clamp({ cx: 600, cy: 420, k: 500 }, stage, page).k).toBe(10);
	});
});

describe("overview", () => {
	it("is the page centre at the fit scale", () => {
		const view = overview(stage, page);
		expect(view.cx).toBeCloseTo(595.275, 3);
		expect(view.k).toBeCloseTo(FIT, 4);
	});
});

describe("frame", () => {
	it("centres the region and caps the zoom at 4 times the overview", () => {
		// A 100 x 50 pt region with 16 pt around it is 132 x 82: it would fit at min(1000/132, 600/82) * 0.9 = 6.585 px per
		// point, which is past 4 * 0.68416 = 2.7367.
		const view = frame({ x0: 500, y0: 400, x1: 600, y1: 450 }, stage, page);
		expect(view.cx).toBe(550);
		expect(view.cy).toBe(425);
		expect(view.k).toBeCloseTo(4 * FIT, 4);
	});

	it("frames a large region at no less than 2.2 times the overview", () => {
		// A region as wide as the page needs less than 2.2 times the overview, so it is raised to 2.2: 1.50515.
		const view = frame({ x0: 0, y0: 0, x1: 1190, y1: 840 }, stage, page);
		expect(view.k).toBeCloseTo(2.2 * FIT, 4);
	});
});

describe("zoomAt", () => {
	it("keeps the drawing point under the pointer where it was", () => {
		const start = { cx: 600, cy: 420, k: 2 };
		const before = toDrawing(start, stage, 300, 200);
		const next = zoomAt(start, stage, page, 300, 200, 2);
		expect(next.k).toBe(4);
		const after = toDrawing(next, stage, 300, 200);
		expect(after[0]).toBeCloseTo(before[0], 6);
		expect(after[1]).toBeCloseTo(before[1], 6);
	});
});

describe("zoomPath", () => {
	it("starts at the first view and ends at the second", () => {
		const path = zoomPath([100, 200, 1000], [900, 300, 150]);
		const [x0, y0, w0] = path.at(0);
		const [x1, y1, w1] = path.at(1);
		expect(x0).toBeCloseTo(100, 9);
		expect(y0).toBeCloseTo(200, 9);
		expect(w0).toBeCloseTo(1000, 9);
		expect(x1).toBeCloseTo(900, 6);
		expect(y1).toBeCloseTo(300, 6);
		expect(w1).toBeCloseTo(150, 6);
	});

	it("zooms out in the middle of a long trip, so the user keeps their bearings", () => {
		// Two close-up views 2000 points apart: the middle shows more of the drawing than either end.
		const [, , middle] = zoomPath([0, 0, 100], [2000, 0, 100]).at(0.5);
		expect(middle).toBeGreaterThan(100);
	});

	it("only zooms when the centre stays put", () => {
		const [x, y, w] = zoomPath([500, 400, 800], [500, 400, 200]).at(0.5);
		expect([x, y]).toEqual([500, 400]);
		// Half way along the path of a 4 times zoom is the geometric mean, 400.
		expect(w).toBeCloseTo(400, 6);
	});
});

describe("ease and duration", () => {
	it("runs from 0 to 1 with no overshoot, half way at half time", () => {
		expect(ease(0)).toBe(0);
		expect(ease(1)).toBe(1);
		expect(ease(0.5)).toBe(0.5);
		let last = 0;
		for (let t = 0.05; t <= 1; t += 0.05) {
			expect(ease(t)).toBeGreaterThanOrEqual(last);
			expect(ease(t)).toBeLessThanOrEqual(1);
			last = ease(t);
		}
	});

	it("lasts between 480 and 950 ms", () => {
		expect(duration({ S: 0 })).toBe(480);
		expect(duration({ S: 100 })).toBe(950);
	});
});
