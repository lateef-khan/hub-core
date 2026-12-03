import { describe, expect, it } from "vitest";

import { loadRange } from "./load.js";

const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

// A DuckDB stand-in that holds the day files it was given, and takes some time for each change, as the real one does.
function fakeDuck() {
	return {
		days: [],
		live: [],
		async clear() {
			await tick();
			this.days = [];
			this.live = [];
		},
		async addDayFile(bytes) {
			await tick();
			this.days.push(new TextDecoder().decode(bytes));
		},
		async setLive(requests) {
			await tick();
			this.live = [...requests];
		},
	};
}

function load(duck, from, to, signal, requests = []) {
	return loadRange({
		ask: async (from_date, to_date) => {
			const days = [];
			for (let day = new Date(`${from_date}T00:00:00Z`); day <= new Date(`${to_date}T00:00:00Z`); day.setUTCDate(day.getUTCDate() + 1)) {
				const iso = day.toISOString().slice(0, 10);
				days.push({ day: iso, etag: iso, url: iso });
			}
			return { has_bucket: true, days, next_from: null };
		},
		askLive: async () => ({ requests, truncated: false }),
		download: async (url) => new TextEncoder().encode(url),
		cache: null,
		duck,
		from,
		to,
		signal,
		onChange: () => {},
	});
}

describe("loadRange", () => {
	it("keeps only the new range's day files when a range is changed while one loads", async () => {
		const duck = fakeDuck();
		const first = new AbortController();
		const old = load(duck, "2026-11-01", "2026-11-07", first.signal);

		await tick();
		await tick();
		first.abort();
		await load(duck, "2026-11-06", "2026-11-08", new AbortController().signal);
		await old;

		expect(duck.days.sort()).toEqual(["2026-11-06", "2026-11-07", "2026-11-08"]);
	});

	it("keeps a day's runs not shipped yet when DuckDB refuses that day's file", async () => {
		const duck = fakeDuck();
		const addDayFile = duck.addDayFile;
		duck.addDayFile = async function (bytes) {
			if (new TextDecoder().decode(bytes) === "2026-11-02") throw new Error("not a Parquet file");
			return addDayFile.call(this, bytes);
		};
		const run = (day) => ({
			resourceSpans: [{ scopeSpans: [{ spans: [{ spanId: day, startTimeUnixNano: `${BigInt(Date.parse(`${day}T10:00:00Z`)) * 1_000_000n}` }] }] }],
		});

		const done = await load(duck, "2026-11-01", "2026-11-03", new AbortController().signal, [run("2026-11-01"), run("2026-11-02")]);

		expect(done.failedDays).toEqual(["2026-11-02"]);
		expect(duck.live.map((request) => request.resourceSpans[0].scopeSpans[0].spans[0].spanId)).toEqual(["2026-11-02"]);
	});

	it("keeps loading when DuckDB refuses the last day file of a chunk", async () => {
		const duck = fakeDuck();
		const addDayFile = duck.addDayFile;
		duck.addDayFile = async function (bytes) {
			if (new TextDecoder().decode(bytes) === "2026-11-03") throw new Error("not a Parquet file");
			return addDayFile.call(this, bytes);
		};

		const done = await load(duck, "2026-11-01", "2026-11-03", new AbortController().signal);

		expect(done.failedDays).toEqual(["2026-11-03"]);
		expect(duck.days.sort()).toEqual(["2026-11-01", "2026-11-02"]);
	});
});
