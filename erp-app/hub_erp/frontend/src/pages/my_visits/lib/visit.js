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

// The chips of a visit's claim: parts and labor, covered or not. A visit with no claim has no coverage to show.
export function coverageChips(visit) {
	return [
		["Parts", visit.parts_covered],
		["Labor", visit.labor_covered],
	]
		.filter(([, covered]) => covered !== null && covered !== undefined)
		.map(([kind, covered]) => ({ label: `${kind} ${covered ? "covered" : "not covered"}`, theme: covered ? "green" : "gray" }));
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
