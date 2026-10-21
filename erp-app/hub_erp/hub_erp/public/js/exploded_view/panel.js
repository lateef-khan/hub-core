// License: MIT
// What the side panel says about a part's stock and price, from the answer of `get_part_info`. Plain functions.

/** `{kind, quantity}`: "in" (some stock is free), "reserved" (stock on hand, all promised to customer orders), "out", or
 * "unknown" (ERPNext did not answer for the part). `quantity` is the free stock. */
export function stockStatus(info) {
	if (!info) return { kind: "unknown", quantity: 0 };
	if (info.available > 0) return { kind: "in", quantity: info.available };
	if (info.actual > 0) return { kind: "reserved", quantity: 0 };
	return { kind: "out", quantity: 0 };
}

/** The price as text in its currency, or "" when the part has none. A currency code the browser does not know is
 * written after the number. */
export function priceText(info, locale) {
	if (!info || info.price === null || info.price === undefined) return "";
	try {
		return new Intl.NumberFormat(locale, { style: "currency", currency: info.currency }).format(info.price);
	} catch {
		return `${info.price} ${info.currency || ""}`.trim();
	}
}

/** A quantity without trailing zeros: 8, 2.5. */
export function quantityText(value, locale) {
	return new Intl.NumberFormat(locale, { maximumFractionDigits: 3 }).format(value ?? 0);
}
