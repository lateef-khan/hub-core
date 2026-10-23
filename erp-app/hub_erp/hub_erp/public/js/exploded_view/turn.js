// License: MIT
// Which way up the viewer draws a drawing: plain functions, no DOM. A turn is the degrees clockwise the page is turned to
// stand upright, as a PDF's /Rotate is: 0, 90, 180 or 270. The hotspots stay in the page's own space (`paper`, a
// `{width, height}` in points); the camera, the stage and the picture are in the space of the page turned (the view).

export const TURNS = [0, 90, 180, 270];

/** `value` (a number, or text from a form field) as a turn: one of `TURNS`, else 0 (a field that is empty or odd). */
export function normalizeTurn(value) {
	const turn = Number(value);
	return TURNS.includes(turn) ? turn : 0;
}

/** The size of the page turned by `turn`: width and height swap for a quarter turn. */
export function turnedPage(turn, paper) {
	return turn === 90 || turn === 270 ? { width: paper.height, height: paper.width } : { width: paper.width, height: paper.height };
}

/** The function from a point [x, y] of the page to the same point of the page turned by `turn`. */
export function toView(turn, paper) {
	const { width, height } = paper;
	if (turn === 90) return (x, y) => [height - y, x];
	if (turn === 180) return (x, y) => [width - x, height - y];
	if (turn === 270) return (x, y) => [y, width - x];
	return (x, y) => [x, y];
}

/** The function from a point [x, y] of the page turned by `turn` back to the page: the way back of `toView`. */
export function toPaper(turn, paper) {
	const { width, height } = paper;
	if (turn === 90) return (x, y) => [y, height - x];
	if (turn === 180) return (x, y) => [width - x, height - y];
	if (turn === 270) return (x, y) => [width - y, x];
	return (x, y) => [x, y];
}

/** A move [dx, dy] on the page turned by `turn` as the same move on the page: `toPaper` without the shift. */
export function moveToPaper(turn, dx, dy) {
	if (turn === 90) return [dy, -dx];
	if (turn === 180) return [-dx, -dy];
	if (turn === 270) return [-dy, dx];
	return [dx, dy];
}

/** The region `{x0, y0, x1, y1}` of the page as the region of the page turned by `turn`. */
export function regionToView(turn, paper, region) {
	const point = toView(turn, paper);
	const [ax, ay] = point(region.x0, region.y0);
	const [bx, by] = point(region.x1, region.y1);
	return { x0: Math.min(ax, bx), y0: Math.min(ay, by), x1: Math.max(ax, bx), y1: Math.max(ay, by) };
}

/** The SVG `transform` that draws page-space shapes on the page turned by `turn`: `toView` as a matrix. */
export function turnTransform(turn, paper) {
	const { width, height } = paper;
	if (turn === 90) return `matrix(0 1 -1 0 ${height} 0)`;
	if (turn === 180) return `matrix(-1 0 0 -1 ${width} ${height})`;
	if (turn === 270) return `matrix(0 -1 1 0 0 ${width})`;
	return "";
}

/** The rotation to give pdf.js for a page whose own /Rotate is `own`: pdf.js takes the whole rotation, not the turn on top. */
export function pdfRotation(own, turn) {
	return (((own + turn) % 360) + 360) % 360;
}
