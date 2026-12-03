import { describe, expect, it } from "vitest";

import { firstRange, presetRange, rememberRange } from "./range.js";

function memoryStorage() {
	const values = new Map();
	return { getItem: (key) => values.get(key) ?? null, setItem: (key, value) => values.set(key, String(value)) };
}

// 3 Dec 2026, 14:30 UTC.
const NOW = Date.parse("2026-12-03T14:30:00Z");

describe("the range the page opens with", () => {
	it("is the last 7 days, today included, on a first visit", () => {
		expect(firstRange(memoryStorage(), NOW)).toEqual({ preset: "7d", from: "2026-11-27", to: "2026-12-03" });
	});

	it("is the user's last choice after that: a preset moves on with today, picked days stay", () => {
		const storage = memoryStorage();

		rememberRange(storage, { preset: "30d", from: "2026-10-01", to: "2026-10-30" });
		expect(firstRange(storage, NOW)).toEqual({ preset: "30d", from: "2026-11-04", to: "2026-12-03" });

		rememberRange(storage, { preset: null, from: "2025-01-01", to: "2026-12-03" });
		expect(firstRange(storage, NOW)).toEqual({ preset: null, from: "2025-01-01", to: "2026-12-03" });
	});

	it("is the last 7 days again when what was kept cannot be read", () => {
		const storage = memoryStorage();
		storage.setItem("hub_erp.job_events.range", "{not json");

		expect(firstRange(storage, NOW)).toEqual({ preset: "7d", from: "2026-11-27", to: "2026-12-03" });
	});
});

describe("the preset ranges", () => {
	it("end today and count today in", () => {
		expect(presetRange("today", NOW)).toEqual({ preset: "today", from: "2026-12-03", to: "2026-12-03" });
		expect(presetRange("90d", NOW)).toEqual({ preset: "90d", from: "2026-09-05", to: "2026-12-03" });
		expect(presetRange("1y", NOW)).toEqual({ preset: "1y", from: "2025-12-04", to: "2026-12-03" });
	});
});
