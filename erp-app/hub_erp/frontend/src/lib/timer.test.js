import { describe, expect, it } from "vitest";

import { createTimer, timerKey } from "./timer.js";

function storage(initial = {}) {
	const items = { ...initial };
	return {
		getItem: (key) => (key in items ? items[key] : null),
		setItem: (key, value) => {
			items[key] = value;
		},
		removeItem: (key) => {
			delete items[key];
		},
	};
}

describe("the visit's timer", () => {
	const key = timerKey("dan@example.com", "TASK-1");

	it("is not running before it starts, and counts nothing", () => {
		const timer = createTimer(storage(), key, () => 1000);
		expect(timer.running()).toBeNull();
		expect(timer.elapsed()).toBe(0);
	});

	it("counts the phone's clock from the start, and keeps the server's start for the Timesheet", () => {
		let now = 10_000;
		const timer = createTimer(storage(), key, () => now);
		timer.start("2026-10-22T02:16:00");
		now = 70_000;
		expect(timer.elapsed()).toBe(60_000);
		expect(timer.running().startedAt).toBe("2026-10-22T02:16:00");
	});

	it("is still running after a reload, which is a new timer on the same storage", () => {
		const saved = storage();
		createTimer(saved, key, () => 5000).start("2026-10-22T02:16:00");
		const afterReload = createTimer(saved, key, () => 65_000);
		expect(afterReload.running().startedAt).toBe("2026-10-22T02:16:00");
		expect(afterReload.elapsed()).toBe(60_000);
	});

	it("stops running when cleared", () => {
		const timer = createTimer(storage(), key, () => 1000);
		timer.start("2026-10-22T02:16:00");
		timer.clear();
		expect(timer.running()).toBeNull();
	});

	it("keeps one timer for each person and each visit", () => {
		const saved = storage();
		createTimer(saved, timerKey("dan@example.com", "TASK-1")).start("2026-10-22T02:16:00");
		expect(createTimer(saved, timerKey("dan@example.com", "TASK-2")).running()).toBeNull();
		expect(createTimer(saved, timerKey("sara@example.com", "TASK-1")).running()).toBeNull();
	});

	it("is not running when what is stored is not a timer", () => {
		expect(createTimer(storage({ [key]: "not json" }), key).running()).toBeNull();
		expect(createTimer(storage({ [key]: '{"startedAt": 5}' }), key).running()).toBeNull();
	});
});
