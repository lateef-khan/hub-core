// License: MIT
// The History column: the server's events (`customer_360.history_page`, newest first) as the rows of one list: a heading for each
// day, then the day's events.

const DAY = 10;

// What makes two events the same record, for `usePagedList`.
export const eventKey = (event) => [event.when, event.kind, event.doctype, event.name, event.serial_no, event.detail].join("|");

// `[{key, day, label}]` for a day heading and `[{key, event}]` for an event, in order. A day that is `today` reads "Today", any
// other the user's date (`formatDate`). A heading comes before the first event of a day, whichever page that event was on.
export function timelineRows(events, today, t, formatDate) {
	const rows = [];
	let day = null;
	for (const [index, event] of events.entries()) {
		const eventDay = String(event.when).slice(0, DAY);
		if (eventDay !== day) {
			day = eventDay;
			rows.push({ key: `day-${index}`, day, label: day === today ? t("Today") : formatDate(day) });
		}
		rows.push({ key: `event-${index}`, event });
	}
	return rows;
}
