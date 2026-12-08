// License: MIT
// Loads a range into DuckDB: the day files a chunk at a time (day_links.js), each from the browser's cache when its version
// tag is the same (day_cache.js) and else downloaded, and the spans not shipped yet (live.js). `onChange(progress)` runs after
// each step that changes the data while more is to come, so the page draws what is loaded so far. It does not run after the
// last step: the page draws once when `loadRange` ends, as each drawing takes DuckDB's one worker for a while on a year.
import { chunkCount, dayCount, walkDayLinks } from "./day_links.js";
import { keptLive, requestDay } from "./live.js";

// Day files downloaded at once.
const PARALLEL = 6;

// Each DuckDB's changes, one after the other for every load of it, so a new load's clear cannot overtake an old load's step.
const queues = new WeakMap();

// `ask(from, to)` is `get_day_links`, `askLive()` is `get_live_events`, `download(url)` gives a day file's bytes. `cache` may
// be null (a browser with no private file system). Gives `{ hasBucket, truncated, failedDays, stopped }`.
export async function loadRange({ ask, askLive, download, cache, duck, from, to, signal, onChange }) {
	const progress = {
		chunk: 0,
		chunks: chunkCount(from, to),
		days: 0,
		totalDays: dayCount(from, to),
		fromCache: 0,
		downloaded: 0,
		bytes: 0,
		done: false,
	};
	const fileDays = new Set();
	const failedDays = [];
	let live = null;
	let liveDays = new Set();
	let walking = true;

	// DuckDB's changes go one after the other, in the order they were asked for. A step of a stopped load does nothing.
	let queue = Promise.resolve();
	const change = (step) => {
		const done = (queues.get(duck) ?? Promise.resolve()).then(() => (signal?.aborted ? undefined : step()));
		queue = done.catch(() => {});
		queues.set(duck, queue);
		return done;
	};
	const showLive = () => change(() => duck.setLive(keptLive(live.requests, fileDays)));

	await change(() => duck.clear({ from, to }));

	const liveLoaded = askLive().then(async (answer) => {
		if (signal?.aborted) return;
		live = answer;
		liveDays = new Set(answer.requests.map(requestDay));
		await showLive();
		if (walking && !signal?.aborted) onChange({ ...progress });
	});
	// A refused live call ends the load below, after the walk; until then it must not count as unhandled.
	liveLoaded.catch(() => {});

	const walked = await walkDayLinks(
		ask,
		from,
		to,
		async (chunk) => {
			const files = [];
			await eachAtMost(PARALLEL, chunk.days, async (day) => {
				if (signal?.aborted) return;

				try {
					files.push({ day: day.day, bytes: await dayFile(day, cache, download, progress) });
				} catch {
					failedDays.push(day.day);
				}
			});

			// The chunk's files go into DuckDB in one insert (lib/duck.js `addDayFiles`).
			if (files.length && !signal?.aborted) {
				await change(async () => {
					const refused = await duck.addDayFiles(files);
					for (const { day } of files) {
						if (refused.includes(day)) failedDays.push(day);
						else fileDays.add(day);
					}
				}).catch(() => failedDays.push(...files.map((file) => file.day)));
			}

			progress.chunk += 1;
			progress.days = Math.min(progress.totalDays, progress.chunk * 92);
			if (live && chunk.days.some((day) => liveDays.has(day.day))) await showLive();
			await queue;
			if (!signal?.aborted && progress.chunk < progress.chunks) onChange({ ...progress });
		},
		signal
	);
	walking = false;

	await liveLoaded;
	await queue;

	return { hasBucket: walked.hasBucket, truncated: Boolean(live?.truncated), failedDays, stopped: walked.stopped || Boolean(signal?.aborted) };
}

async function dayFile(day, cache, download, progress) {
	const kept = await cache?.get(day.day, day.etag).catch(() => null);
	if (kept) {
		progress.fromCache += 1;
		return kept;
	}

	const bytes = await download(day.url);
	progress.downloaded += 1;
	progress.bytes += bytes.byteLength;
	// A full or refused browser store only costs a download next time.
	await cache?.put(day.day, day.etag, bytes).catch(() => {});
	return bytes;
}

async function eachAtMost(limit, items, work) {
	const waiting = [...items];
	const workers = Array.from({ length: Math.min(limit, waiting.length) }, async () => {
		while (waiting.length) await work(waiting.shift());
	});
	await Promise.all(workers);
}
