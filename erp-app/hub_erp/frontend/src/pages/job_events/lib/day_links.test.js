import { describe, expect, it } from "vitest";

import { chunkCount, walkDayLinks } from "./day_links.js";

// A fake of `get_day_links` that answers as the merged server does (docs/erp-app/job-events-reading.md): the chunks of
// 1 Jan 2025 to 3 Dec 2026, and the order of the calls and of the work done on each chunk.
function fakeServer(answers) {
	const log = [];
	const ask = async (from_date, to_date) => {
		log.push(`ask ${from_date} ${to_date}`);
		const answer = answers[from_date];
		if (!answer) throw new Error(`no chunk starts on ${from_date}`);
		return answer;
	};
	return { ask, log };
}

const day = (name) => ({ day: name, url: `https://bucket.example/${name}`, etag: `"${name}"`, size: 100 });

describe("walking a range through get_day_links' cursor", () => {
	it("asks again from each next_from with the same end, and uses a chunk's links before it asks for the next", async () => {
		const server = fakeServer({
			"2025-01-01": { has_bucket: true, days: [day("2025-01-01")], next_from: "2025-04-03" },
			"2025-04-03": { has_bucket: true, days: [], next_from: "2025-07-04" },
			"2025-07-04": { has_bucket: true, days: [day("2025-07-04"), day("2025-07-05")], next_from: null },
		});

		const done = await walkDayLinks(server.ask, "2025-01-01", "2025-09-30", async (chunk) => {
			server.log.push(`use ${chunk.from} ${chunk.days.map((d) => d.day).join(",")}`);
		});

		expect(server.log).toEqual([
			"ask 2025-01-01 2025-09-30",
			"use 2025-01-01 2025-01-01",
			"ask 2025-04-03 2025-09-30",
			"use 2025-04-03 ",
			"ask 2025-07-04 2025-09-30",
			"use 2025-07-04 2025-07-04,2025-07-05",
		]);
		expect(done).toEqual({ hasBucket: true, stopped: false });
	});

	it("stops after the first answer when the site has no bucket", async () => {
		const server = fakeServer({ "2026-11-27": { has_bucket: false, days: [], next_from: null } });
		const chunks = [];

		const done = await walkDayLinks(server.ask, "2026-11-27", "2026-12-03", async (chunk) => chunks.push(chunk));

		expect(server.log).toEqual(["ask 2026-11-27 2026-12-03"]);
		expect(chunks).toEqual([]);
		expect(done).toEqual({ hasBucket: false, stopped: false });
	});

	it("asks for no more chunks once the signal is aborted", async () => {
		const server = fakeServer({
			"2025-01-01": { has_bucket: true, days: [day("2025-01-01")], next_from: "2025-04-03" },
		});
		const stop = new AbortController();

		const done = await walkDayLinks(server.ask, "2025-01-01", "2025-09-30", async () => stop.abort(), stop.signal);

		expect(server.log).toEqual(["ask 2025-01-01 2025-09-30"]);
		expect(done).toEqual({ hasBucket: true, stopped: true });
	});
});

describe("how many chunks a range takes", () => {
	it("is one chunk per 92 days: 1 Jan 2025 to 3 Dec 2026 (702 days) is 8", () => {
		expect(chunkCount("2025-01-01", "2026-12-03")).toBe(8);
		expect(chunkCount("2026-11-27", "2026-12-03")).toBe(1);
		expect(chunkCount("2026-01-01", "2026-04-02")).toBe(1);
		expect(chunkCount("2026-01-01", "2026-04-03")).toBe(2);
	});
});
