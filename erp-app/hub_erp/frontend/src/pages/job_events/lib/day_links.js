// License: MIT
// The day files of a range, one chunk at a time, through `get_day_links`' cursor (docs/erp-app/job-events-reading.md).
// A range of any length is allowed: the server answers for at most `CHUNK_DAYS` days a call and gives `next_from`, the
// day the next chunk starts on. A link works for 300 seconds, so a chunk's files are downloaded (`useChunk`) before the
// next chunk is asked for.

// The most days one call answers for (hub_erp/job_events/api.py `CHUNK_DAYS`).
export const CHUNK_DAYS = 92;

const DAY_MS = 86_400_000;

// `ask(from_date, to_date)` is the call of `get_day_links`. `useChunk({ from, days })` gets each chunk with its days, oldest
// first, and is awaited. Gives `{ hasBucket, stopped }`: `stopped` is true when `signal` ended the walk early.
export async function walkDayLinks(ask, from, to, useChunk, signal) {
	let next = from;

	while (next) {
		if (signal?.aborted) return { hasBucket: true, stopped: true };

		const answer = await ask(next, to);
		if (!answer.has_bucket) return { hasBucket: false, stopped: false };

		await useChunk({ from: next, days: answer.days });
		next = answer.next_from;
	}

	return { hasBucket: true, stopped: Boolean(signal?.aborted) };
}

// The number of calls a range takes, for the page's progress strip. Both days are `YYYY-MM-DD` and included.
export function chunkCount(from, to) {
	return Math.ceil(dayCount(from, to) / CHUNK_DAYS);
}

// The days from `from` to `to`, both included.
export function dayCount(from, to) {
	return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / DAY_MS) + 1;
}
