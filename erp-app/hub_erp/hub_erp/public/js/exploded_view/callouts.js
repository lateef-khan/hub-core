// License: MIT
// The callout numbers of the hotspot editor: how a typed number is made into the number the BOM is matched with, and
// what the BOM says about the numbers the drawing has. `callouts` is the `callouts` of `get_view`: the BOM lines by
// callout number.

/** The number as the server compares it (`rule.callout_key`): text with no spaces around it. A tilde is a dash, as the
 * import reads it (`11~3` is `11-3`). */
export function calloutKey(value) {
	return value === null || value === undefined ? "" : String(value).trim().replaceAll("~", "-");
}

/** The number as a spot and a BOM line are matched with (`rule.match_key`): `calloutKey` with no leading zero in each
 * run of digits, so the BOM's `43~01` is the drawing's `43-1`. Letters stay: 51L and 51R are two callouts. */
export function matchKey(value) {
	return calloutKey(value).replace(/\d+/g, (digits) => digits.replace(/^0+/, "") || "0");
}

/** The BOM lines that carry `number`, under every BOM number that matches it (`matchKey`): none when the number is
 * empty or not on the BOM. */
export function linesFor(callouts, number) {
	const key = matchKey(number);
	if (!key) return [];
	return Object.entries(callouts || {}).flatMap(([bomNumber, lines]) => (matchKey(bomNumber) === key ? lines : []));
}

const byNumber = (a, b) => a.localeCompare(b, undefined, { numeric: true });

/** The BOM numbers, as the BOM writes them, that no spot matches (`matchKey`), in number order (11-3 after 11-2, 100
 * after 20). */
export function unusedNumbers(callouts, spots) {
	const used = new Set(spots.map((spot) => matchKey(spot.callout_number)));
	return Object.keys(callouts || {}).filter((number) => !used.has(matchKey(number))).sort(byNumber);
}

/** How many spots there are, how many a person has not checked, how many have no number, and how many carry a number no
 * BOM line has (those with no number are counted only as `empty`). */
export function tally(spots, callouts) {
	let unchecked = 0;
	let empty = 0;
	let unmatched = 0;
	for (const spot of spots) {
		if (!spot.checked) unchecked++;
		if (!calloutKey(spot.callout_number)) empty++;
		else if (!linesFor(callouts, spot.callout_number).length) unmatched++;
	}
	return { total: spots.length, unchecked, empty, unmatched };
}
