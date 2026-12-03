// License: MIT
// The date range of the Job Events page. Days are UTC days, as the day files are. The page opens on the last 7 days the first
// time, and on the user's last choice after that (kept in the browser's storage): a preset moves on with today, picked days stay.

const KEY = "hub_erp.job_events.range";
const DAY_MS = 86_400_000;

// Each preset, and how many days it holds, today included.
export const PRESETS = { today: 1, "7d": 7, "30d": 30, "90d": 90, "1y": 365 };
const FIRST = "7d";

export function presetRange(preset, now) {
	const to = utcDay(now);
	return { preset, from: utcDay(now - (PRESETS[preset] - 1) * DAY_MS), to };
}

export function firstRange(storage, now) {
	const kept = readKept(storage);
	if (kept?.preset in PRESETS) return presetRange(kept.preset, now);
	if (kept && isDay(kept.from) && isDay(kept.to) && kept.from <= kept.to) return { preset: null, from: kept.from, to: kept.to };

	return presetRange(FIRST, now);
}

export function rememberRange(storage, range) {
	const kept = range.preset ? { preset: range.preset } : { from: range.from, to: range.to };
	storage.setItem(KEY, JSON.stringify(kept));
}

export function utcDay(time) {
	return new Date(time).toISOString().slice(0, 10);
}

function readKept(storage) {
	try {
		return JSON.parse(storage.getItem(KEY) || "null");
	} catch {
		return null;
	}
}

function isDay(value) {
	return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value);
}
