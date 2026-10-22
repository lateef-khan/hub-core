// License: MIT
// The History column: the server's events (`customer_360.history_of`, newest first) as days, each with its lines.

const DAY = 10;

// `[{day, label, events}]`: a day that is `today` reads "Today", any other the user's date (`formatDate`). Events keep their order.
export function dayGroups(events, today, t, formatDate) {
	const groups = [];
	for (const [index, event] of events.entries()) {
		const day = String(event.when).slice(0, DAY);
		let group = groups.at(-1);
		if (!group || group.day !== day) {
			group = { day, label: day === today ? t("Today") : formatDate(day), events: [] };
			groups.push(group);
		}
		group.events.push({ ...event, key: `${index}-${event.doctype || event.kind}-${event.name || ""}` });
	}
	return groups;
}
