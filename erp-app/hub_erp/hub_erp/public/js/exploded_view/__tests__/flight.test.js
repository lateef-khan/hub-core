import { describe, expect, it } from "vitest";
import { createFlight } from "../flight.js";

const page = { width: 1190.55, height: 841.89 };
const stage = { width: 1000, height: 600 };

// A clock and a frame timer the test turns by hand: `advance(ms)` runs the frames that fall due, 16 ms apart.
function setup({ reduced = false } = {}) {
	const clock = { time: 0, queue: new Map(), nextId: 1 };
	const writes = [];
	let camera = { cx: 595.275, cy: 420.945, k: 0.68416 };
	const flight = createFlight({
		read: () => camera,
		write: (next) => {
			camera = next;
			writes.push(next);
		},
		bounds: () => ({ stage, page }),
		reducedMotion: () => reduced,
		now: () => clock.time,
		request: (fn) => {
			clock.queue.set(clock.nextId, fn);
			return clock.nextId++;
		},
		cancel: (id) => clock.queue.delete(id),
	});
	const advance = (ms) => {
		for (let spent = 0; spent < ms; spent += 16) {
			clock.time += 16;
			const due = [...clock.queue];
			clock.queue.clear();
			for (const [, fn] of due) fn();
		}
	};
	return { flight, writes, advance, camera: () => camera };
}

const A = { cx: 300, cy: 200, k: 2.5 };
const B = { cx: 900, cy: 600, k: 3 };

describe("flyTo", () => {
	it("ends exactly on the target, over many frames", () => {
		const { flight, writes, advance, camera } = setup();
		flight.flyTo(A);
		expect(flight.flying()).toBe(true);
		advance(1200);
		expect(flight.flying()).toBe(false);
		expect(camera()).toEqual({ cx: 300, cy: 200, k: 2.5 });
		expect(writes.length).toBeGreaterThan(20);
	});

	it("moves to the target in one step when the user asks for less motion", () => {
		const { flight, writes, camera } = setup({ reduced: true });
		flight.flyTo(A);
		expect(writes).toHaveLength(1);
		expect(camera()).toEqual({ cx: 300, cy: 200, k: 2.5 });
		expect(flight.flying()).toBe(false);
	});

	it("moves at once when it is told to be instant", () => {
		const { flight, writes } = setup();
		flight.flyTo(A, { instant: true });
		expect(writes).toHaveLength(1);
	});

	it("holds the target inside the bounds", () => {
		const { flight, camera } = setup({ reduced: true });
		flight.flyTo({ cx: -9999, cy: 420, k: 2 });
		expect(camera().cx).toBe(230);
	});

	it("starts a second move from where the first had got to, and the first never writes again", () => {
		const { flight, writes, advance, camera } = setup();
		flight.flyTo(A);
		advance(240);
		const middle = camera();
		expect(middle).not.toEqual({ cx: 300, cy: 200, k: 2.5 });
		const count = writes.length;
		flight.flyTo(B);
		advance(1200);
		expect(camera()).toEqual({ cx: 900, cy: 600, k: 3 });
		// Nothing after the second call is on the way to A: the first frame heads from `middle` towards B.
		expect(writes.slice(count).every((camera) => camera.cx > middle.cx - 1)).toBe(true);
	});

	it("survives five quick picks and ends on the last", () => {
		const { flight, advance, camera } = setup();
		for (const target of [A, B, A, B, A]) {
			flight.flyTo(target);
			advance(80);
		}
		advance(1200);
		expect(camera()).toEqual({ cx: 300, cy: 200, k: 2.5 });
		expect(flight.flying()).toBe(false);
	});

	it("stops where it is when told to stop", () => {
		const { flight, writes, advance } = setup();
		flight.flyTo(A);
		advance(200);
		flight.stop();
		const count = writes.length;
		advance(1200);
		expect(writes).toHaveLength(count);
		expect(flight.flying()).toBe(false);
	});
});
