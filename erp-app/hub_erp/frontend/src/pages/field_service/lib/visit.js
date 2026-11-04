// License: MIT
// What the visit screens show, from the server's answers (hub_erp/service/phone_visit.py). No Vue, so a test reads it as it is.

// The server writes a date and time as "2026-10-24 03:15:50.733343", the wall clock of the site. It is shown as written:
// the Date takes those numbers as the browser's own wall clock, so a technician reads the time the planner set.
export function parseServerDateTime(text) {
	const match = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?/.exec(text || "");
	if (!match) return null;
	const [, year, month, day, hour = "0", minute = "0", second = "0"] = match;
	return new Date(Number(year), Number(month) - 1, Number(day), Number(hour), Number(minute), Number(second));
}

const TIME = { hour: "numeric", minute: "2-digit" };
const DAY = { weekday: "short", month: "short", day: "numeric" };
const FULL_DAY = { year: "numeric", month: "short", day: "numeric" };

// "Oct 21, 2026": the day a job was finished, from the server's date or date and time. Empty when there is none.
export function dayLabel(text, locale) {
	return parseServerDateTime(text)?.toLocaleDateString(locale, FULL_DAY) ?? "";
}

// "9:00 AM - 11:00 AM", with the day in front when `withDay` (the groups that are not today). A visit with no end shows its start.
export function timeWindow(start, end, { withDay = false, locale } = {}) {
	const from = parseServerDateTime(start);
	if (!from) return "";
	const to = parseServerDateTime(end);
	if (!to && !from.getHours() && !from.getMinutes() && !from.getSeconds()) return withDay ? from.toLocaleDateString(locale, DAY) : "";
	const time = (date) => date.toLocaleTimeString(locale, TIME);
	let text = to && to > from ? `${time(from)} - ${time(to)}` : time(from);
	if (to && to.toDateString() !== from.toDateString()) text = `${time(from)} - ${to.toLocaleDateString(locale, DAY)} ${time(to)}`;
	return withDay ? `${from.toLocaleDateString(locale, DAY)}, ${text}` : text;
}

// The chips of a visit's claim: each component of its unit's coverage, covered or not. A visit with no claim has no coverage
// to show, and neither has a unit with no coverage.
export function coverageChips(visit) {
	return (visit.components || []).map((row) => ({
		label: `${row.component} ${row.covered ? "covered" : "not covered"}`,
		theme: row.covered ? "green" : "gray",
	}));
}

// "1:05:09" for the timer.
export function clock(milliseconds) {
	const seconds = Math.max(0, Math.floor(milliseconds / 1000));
	const pad = (number) => String(number).padStart(2, "0");
	return `${Math.floor(seconds / 3600)}:${pad(Math.floor(seconds / 60) % 60)}:${pad(seconds % 60)}`;
}

// "2 h", "1.5 h", "0 h": hours the way a technician says them.
export function hoursLabel(hours) {
	return `${Number(Number(hours || 0).toFixed(2))} h`;
}

// What `complete_visit` takes: the Task form's own fields, so the Task's hooks run as they do for the Desk form.
export function completionArguments(visit, { completionStatus, workDone, signedBy, signature }) {
	return {
		task: visit.name,
		completion_status: completionStatus,
		work_done: workDone,
		signed_by: signedBy,
		signature: signature || undefined,
	};
}

// What the badge of a finished job says: a job the office has not reviewed yet says so, the others how they ended.
export function doneLabel(job) {
	return job.status === "Pending Review" ? "Waiting for review" : job.completion_status || job.status;
}

export function doneTheme(job) {
	if (job.status === "Cancelled") return "red";
	if (job.status === "Pending Review") return "blue";
	return job.completion_status === "Fully Completed" ? "green" : "amber";
}
