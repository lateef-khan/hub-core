// License: MIT
// Navigate opens the phone's own map app, not one we name: the link is the platform's built-in one, so the person's
// default app (or the phone's chooser) takes it.
// - Android: a `geo:` link. The phone opens its default map app, or asks which one.
// - iPhone, iPad and Mac: Apple's directions link. It opens Apple Maps, or the person's Navigation default where iOS has one.
// - Any other computer has no map app: Google's web directions (the server's `maps_url`) in a new tab.
// A job is `{ lat, lng, label, address, maps_url }`; the point is used when it has one, else the address text.

export function platformOf(userAgent) {
	if (/Android/i.test(userAgent)) return "android";
	if (/iPhone|iPad|iPod|Macintosh/i.test(userAgent)) return "apple";
	return "desktop";
}

// `{ url, newTab }`, or null when the job has no place.
export function navigateLink(platform, job) {
	const placed = job.lat != null && job.lng != null;
	const coordinates = `${job.lat},${job.lng}`;

	if (platform === "desktop") {
		return job.maps_url ? { url: job.maps_url, newTab: true } : null;
	}

	if (!placed && !job.address) return null;

	if (platform === "android") {
		const label = job.label ? `(${encode(job.label)})` : "";
		return { url: placed ? `geo:0,0?q=${coordinates}${label}` : `geo:0,0?q=${encode(job.address)}`, newTab: false };
	}

	return { url: `https://maps.apple.com/directions?destination=${placed ? coordinates : encode(job.address)}`, newTab: false };
}

// encodeURIComponent leaves brackets as they are, and a bracket in a label would end the label of a `geo:` link.
function encode(text) {
	return encodeURIComponent(text).replaceAll("(", "%28").replaceAll(")", "%29");
}
