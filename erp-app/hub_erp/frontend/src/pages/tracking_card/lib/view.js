// License: MIT
// What the card shows of an answer of `hub_erp.shipping.tracking.api.track`: the status as a badge, the times as the user
// writes them, the places, and the line that says why there is no live status.

// Each status of the answer (shipping/tracking/types/tracking_status.py), its words and its badge's colour.
const STATUS = {
	pre_transit: { label: "Label created", theme: "gray" },
	in_transit: { label: "In transit", theme: "blue" },
	out_for_delivery: { label: "Out for delivery", theme: "blue" },
	delivered: { label: "Delivered", theme: "green" },
	exception: { label: "Exception", theme: "red" },
	returned: { label: "Returned to sender", theme: "orange" },
	unknown: { label: "Unknown", theme: "gray" },
};

// `formatDate` writes a day (`YYYY-MM-DD`), `formatDateTime` a time (`YYYY-MM-DD HH:MM:SS`), as the user's.
export function trackingView(answer, __, formatDate, formatDateTime) {
	const when = (value) => {
		if (!value) return "";

		if (value.length <= 10) return formatDate(value);

		return formatDateTime(value);
	};
	const event = (found) => ({ when: when(found.time), place: found.place || "", description: found.description });
	const status = STATUS[answer.status] || STATUS.unknown;
	const carrierName = answer.carrier_name || "";

	return {
		badge: { label: __(status.label), theme: status.theme },
		carrierName,
		link: answer.link || "",
		linkLabel: __("Open on {0}", [carrierName]),
		estimated: when(answer.estimated_delivery),
		lastUpdate: answer.last_update ? event(answer.last_update) : null,
		events: (answer.events || []).map(event),
		note: noteOf(answer, __),
	};
}

function noteOf(answer, __) {
	if (answer.failure) return answer.failure.message;

	if (answer.provider) return "";

	return answer.link ? __("Live status is not set up for this carrier. Open the carrier's page to see it.") : __("The carrier of this tracking number is not known.");
}
