// License: MIT
// The one transition function of the viewer. `flyTo` moves the camera from wherever it is now (even in the middle of a
// move) to a target, along the smooth zoom path. A new move cancels the one running, so quick clicks cannot leave two
// moves fighting over the camera. The clock and the frame timer are given, so a test can drive it by hand.
import { clamp, duration, ease, fromView, zoomPath } from "./camera.js";

/**
 * `read()` gives the camera now; `write(camera)` sets it; `bounds()` gives `{stage, page}` for `clamp`; `reducedMotion()` is true when the user asks for
 * less motion; `now()`, `request(fn)` and `cancel(id)` are `performance.now`, `requestAnimationFrame` and
 * `cancelAnimationFrame`.
 */
export function createFlight({ read, write, bounds, reducedMotion, now, request, cancel }) {
	let running = null;

	function stop() {
		if (running) cancel(running.id);
		running = null;
	}

	function flyTo(target, { instant = false } = {}) {
		stop();
		const { stage, page } = bounds();
		const to = clamp(target, stage, page);
		const from = read();
		if (instant || reducedMotion() || (from.k === to.k && from.cx === to.cx && from.cy === to.cy)) {
			write(to);
			return;
		}
		const path = zoomPath([from.cx, from.cy, stage.width / from.k], [to.cx, to.cy, stage.width / to.k]);
		const length = duration(path);
		const start = now();
		const move = { id: 0 };
		running = move;
		const step = () => {
			if (running !== move) return;
			const t = Math.min(1, (now() - start) / length);
			if (t < 1) {
				write(clamp(fromView(path.at(ease(t)), stage.width), stage, page));
				move.id = request(step);
			} else {
				running = null;
				write(to);
			}
		};
		move.id = request(step);
	}

	return { flyTo, stop, flying: () => running !== null };
}
