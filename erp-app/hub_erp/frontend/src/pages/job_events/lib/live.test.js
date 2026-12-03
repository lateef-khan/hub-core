import { describe, expect, it } from "vitest";

import { keptLive, requestDay } from "./live.js";

// One job run as `get_live_events` sends it: an OTLP JSON request whose root span started at `start` (nanoseconds).
function run(traceId, start) {
	return {
		resourceSpans: [
			{
				resource: { attributes: [] },
				scopeSpans: [
					{
						scope: { name: "hub_erp.job_events" },
						spans: [
							{ traceId, spanId: "a1", name: "job", startTimeUnixNano: start, endTimeUnixNano: start },
							{ traceId, spanId: "a2", parentSpanId: "a1", name: "item", startTimeUnixNano: "1", endTimeUnixNano: "1" },
						],
					},
				],
			},
		],
	};
}

// 2 Dec 2026 23:59:59 UTC and 3 Dec 2026 00:00:01 UTC, in nanoseconds.
const LATE_ON_2_DEC = "1796255999000000000";
const EARLY_ON_3_DEC = "1796256001000000000";

describe("merging the runs not shipped yet with the day files", () => {
	it("dates a run by its job run's start, as a UTC day", () => {
		expect(requestDay(run("t1", LATE_ON_2_DEC))).toBe("2026-12-02");
		expect(requestDay(run("t2", EARLY_ON_3_DEC))).toBe("2026-12-03");
	});

	it("keeps a run only for a day that has no day file loaded", () => {
		const shipped = run("t1", LATE_ON_2_DEC);
		const notShipped = run("t2", EARLY_ON_3_DEC);

		expect(keptLive([shipped, notShipped], new Set(["2026-12-02"]))).toEqual([notShipped]);
		expect(keptLive([shipped, notShipped], new Set())).toEqual([shipped, notShipped]);
	});
});
