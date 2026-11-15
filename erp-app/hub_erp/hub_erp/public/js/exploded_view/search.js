// License: MIT
// Search the callouts of a view by callout number, part code or part name.

/** The text a callout is written with in a search: `11~3` is the drawing's way to write `11-3`. */
export function normalise(text) {
	return String(text ?? "")
		.trim()
		.toLowerCase()
		.replaceAll("~", "-");
}

/** One entry per callout number: the number, the first BOM line's code and name, and how many places it is drawn. */
export function buildIndex(byCallout) {
	return [...byCallout].map(([callout, places]) => {
		const line = places[0].lines[0] || {};
		const code = line.item_code || "";
		const name = line.item_name || "";
		return {
			callout,
			code,
			name,
			places: places.length,
			haystack: normalise(`${callout} ${code} ${name}`),
		};
	});
}

/** The entries that hold the query, best first: the exact callout, the exact code, a callout that starts with it, a code
 * that starts with it, then the rest, each group in callout order (11-3 after 11-2, 100 after 20). */
export function search(index, query, limit = 8) {
	const text = normalise(query);
	if (!text) return [];
	const rank = (entry) => {
		if (normalise(entry.callout) === text) return 0;
		if (normalise(entry.code) === text) return 1;
		if (normalise(entry.callout).startsWith(text)) return 2;
		if (normalise(entry.code).startsWith(text)) return 3;
		return 4;
	};
	return index
		.filter((entry) => entry.haystack.includes(text))
		.sort((a, b) => rank(a) - rank(b) || a.callout.localeCompare(b.callout, undefined, { numeric: true }))
		.slice(0, limit);
}
