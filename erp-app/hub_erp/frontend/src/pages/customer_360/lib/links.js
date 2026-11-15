// License: MIT
// The links of the customer header. A value that is not safe or not usable gives none, and the page shows no button.

// `tel:` with the digits, and a leading + when the number has one: "+1 512 555 0142" gives "tel:+15125550142".
export function telLink(phone) {
	const text = String(phone || "").trim();
	const digits = text.replace(/\D/g, "");
	if (!digits) return null;

	const plus = text.startsWith("+") ? "+" : "";
	return `tel:${plus}${digits}`;
}

export function mailLink(email) {
	const text = String(email || "").trim();
	return /^[^\s@]+@[^\s@]+$/.test(text) ? `mailto:${text}` : null;
}

// The Conversation is a web address the server checked, and a script that sets a field by other means could put anything
// there, so only http and https are opened.
export function chatLink(url) {
	try {
		const parsed = new URL(String(url || ""));
		return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.href : null;
	} catch {
		return null;
	}
}
