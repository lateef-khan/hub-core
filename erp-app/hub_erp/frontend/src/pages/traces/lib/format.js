// License: MIT
// How the Traces page writes a number, a time span and a moment.
import { __ } from "../../../shared/i18n.js";

// A time span in microseconds: "0.04 s", "2.4 s", "6 m 12 s", "1 h 5 m".
export function duration(us) {
	if (us === null || us === undefined || Number.isNaN(us)) return "—";

	const seconds = us / 1e6;
	if (seconds < 10) return __("{0} s", [seconds.toFixed(2)]);
	if (seconds < 60) return __("{0} s", [seconds.toFixed(1)]);

	const minutes = Math.floor(seconds / 60);
	if (minutes < 60) return __("{0} m {1} s", [minutes, Math.round(seconds % 60)]);
	return __("{0} h {1} m", [Math.floor(minutes / 60), minutes % 60]);
}

export function count(value) {
	return value === null || value === undefined ? "—" : new Intl.NumberFormat().format(value);
}

// How many values a field has: "1 value", "12 values".
export function valueCount(n) {
	return n === 1 ? __("1 value") : __("{0} values", [count(n)]);
}

// A moment (milliseconds) in the user's own time: "3 Dec, 14:31:02".
export function moment(ms) {
	return new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(ms);
}

// A moment with its weekday and year, for the run's own heading.
export function longMoment(ms) {
	return new Intl.DateTimeFormat(undefined, { dateStyle: "full", timeStyle: "medium" }).format(ms);
}

// A day (`YYYY-MM-DD`, UTC) as "4 Nov 2026".
export function day(text) {
	return new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(Date.parse(`${text}T00:00:00Z`));
}

export function megabytes(bytes) {
	return __("{0} MB", [(bytes / 1024 / 1024).toFixed(1)]);
}

// The last part of a dotted name, and the rest: `hub_erp.shared.merged_jobs.move_due_keys` is `move_due_keys` in
// `hub_erp.shared.merged_jobs`.
export function splitName(name) {
	const at = (name || "").lastIndexOf(".");
	return at < 0 ? { short: name || "", module: "" } : { short: name.slice(at + 1), module: name.slice(0, at) };
}
