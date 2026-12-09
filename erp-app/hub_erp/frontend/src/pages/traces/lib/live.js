// License: MIT
// The spans not shipped yet (`get_live_events`) join the day files as one set of spans (docs/erp-app/traces-reading.md):
// a request counts only for a day that has no day file. The query also drops a span whose trace and span id a day file
// already has (duck.js), for a closed file whose ship failed part way.

// The UTC day (`YYYY-MM-DD`) of a request: the start of its root span, the span with no parent, else of its first span.
export function requestDay(request) {
	const spans = request.resourceSpans?.flatMap((resource) => resource.scopeSpans?.flatMap((scope) => scope.spans ?? []) ?? []) ?? [];
	const root = spans.find((span) => !span.parentSpanId) ?? spans[0];
	if (!root?.startTimeUnixNano) return null;

	return new Date(Number(BigInt(root.startTimeUnixNano) / 1_000_000n)).toISOString().slice(0, 10);
}

// The requests of the days not in `fileDays` (a Set of `YYYY-MM-DD`: the days whose file is loaded).
export function keptLive(requests, fileDays) {
	return requests.filter((request) => !fileDays.has(requestDay(request)));
}
