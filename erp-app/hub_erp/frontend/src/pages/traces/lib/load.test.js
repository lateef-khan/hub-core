import { describe, expect, it } from "vitest";

import { CHUNK_DAYS } from "./day_links.js";
import { loadRange } from "./load.js";

const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

// A DuckDB stand-in that holds the day files it was given, and takes some time for each change, as the real one does. It
// cannot read the files of the days in `refused`.
function fakeDuck(refused = []) {
	return {
		days: [],
		live: [],
		inserts: [],
		async clear() {
			await tick();
			this.days = [];
			this.live = [];
		},
		async addDayFiles(files) {
			await tick();
			this.inserts.push(files.length);
			const read = files.filter((file) => !refused.includes(file.day));
			this.days.push(...read.map((file) => new TextDecoder().decode(file.bytes)));
			return files.filter((file) => refused.includes(file.day)).map((file) => file.day);
		},
		async setLive(requests) {
			await tick();
			this.live = [...requests];
		},
	};
}

function load(duck, from, to, signal, requests = [], onChange = () => {}) {
	return loadRange({
		// `get_day_links`: at most `CHUNK_DAYS` days a call, every day with a file.
		ask: async (from_date, to_date) => {
			const days = [];
			const day = new Date(`${from_date}T00:00:00Z`);
			for (; day <= new Date(`${to_date}T00:00:00Z`) && days.length < CHUNK_DAYS; day.setUTCDate(day.getUTCDate() + 1)) {
				const iso = day.toISOString().slice(0, 10);
				days.push({ day: iso, etag: iso, url: iso });
			}
			const next = day.toISOString().slice(0, 10);
			return { has_bucket: true, days, next_from: next <= to_date ? next : null };
		},
		askLive: async () => ({ requests, truncated: false }),
		download: async (url) => new TextEncoder().encode(url),
		cache: null,
		duck,
		from,
		to,
		signal,
		onChange,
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

	it("adds each chunk's day files to DuckDB in one go", async () => {
		const duck = fakeDuck();

		await load(duck, "2026-01-01", "2026-04-10", new AbortController().signal);

		expect(duck.inserts).toEqual([92, 8]);
		expect(duck.days).toHaveLength(100);
	});

	it("asks the page to draw after the runs not shipped yet and after each chunk but the last, which the page draws itself", async () => {
		const drawn = [];

		await load(fakeDuck(), "2026-01-01", "2026-04-10", new AbortController().signal, [], (progress) => drawn.push(`${progress.chunk} of ${progress.chunks}`));

		expect(drawn).toEqual(["0 of 2", "1 of 2"]);
	});

	it("keeps a day's runs not shipped yet when DuckDB refuses that day's file", async () => {
		const duck = fakeDuck(["2026-11-02"]);
		const run = (day) => ({
			resourceSpans: [{ scopeSpans: [{ spans: [{ spanId: day, startTimeUnixNano: `${BigInt(Date.parse(`${day}T10:00:00Z`)) * 1_000_000n}` }] }] }],
		});

		const done = await load(duck, "2026-11-01", "2026-11-03", new AbortController().signal, [run("2026-11-01"), run("2026-11-02")]);

		expect(done.failedDays).toEqual(["2026-11-02"]);
		expect(duck.live.map((request) => request.resourceSpans[0].scopeSpans[0].spans[0].spanId)).toEqual(["2026-11-02"]);
	});

	it("keeps loading when DuckDB refuses the last day file of a chunk", async () => {
		const duck = fakeDuck(["2026-11-03"]);

		const done = await load(duck, "2026-11-01", "2026-11-03", new AbortController().signal);

		expect(done.failedDays).toEqual(["2026-11-03"]);
		expect(duck.days.sort()).toEqual(["2026-11-01", "2026-11-02"]);
	});
});
