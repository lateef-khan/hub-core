// License: MIT
// How the editor's spots and the form's hotspot rows go into each other. Plain functions: the form script reads the
// rows, asks `planRows` what to change, and does it.
import { linesFor } from "./callouts.js";

// The fields of a row the editor writes. `anchors` it only writes to a row it adds: it never changes a leader end.
export const FIELDS = ["callout_number", "x", "y", "w", "h", "checked", "source"];

function parseAnchors(value) {
	if (Array.isArray(value)) return value;
	if (typeof value === "string" && value.trim()) {
		try {
			return JSON.parse(value);
		} catch {
			return null;
		}
	}
	return null;
}

// A row's value of a field as a spot holds it: a Check is 0 or 1, and a text field that is empty is "".
function stored(row, field) {
	if (field === "checked") return row.checked ? 1 : 0;
	return field === "callout_number" || field === "source" ? (row[field] ?? "") : row[field];
}

/** The spots for the rows of the form's hotspot table (or the `hotspots` of `get_view`): the key of a spot is its row's name. */
export function spotsFromRows(rows) {
	return rows.map((row) => ({
		key: row.name,
		callout_number: row.callout_number ?? "",
		x: row.x,
		y: row.y,
		w: row.w,
		h: row.h,
		anchors: parseAnchors(row.anchors),
		checked: row.checked ? 1 : 0,
		source: row.source || "",
	}));
}

/** The `hotspots` the viewer is given for the spots: each with the BOM lines of its number. */
export function viewRows(spots, callouts) {
	return spots.map((spot) => ({
		callout_number: spot.callout_number,
		x: spot.x,
		y: spot.y,
		w: spot.w,
		h: spot.h,
		anchors: spot.anchors,
		lines: linesFor(callouts, spot.callout_number),
	}));
}

/**
 * What to do to the form's rows so they are the `spots`. `rows` are the rows now (each with its `name` and the `FIELDS`),
 * `rowOf` is a Map from a spot's key to the name of its row (a spot with no row there is new). Returns
 * - `remove`: names of rows that no spot has any more;
 * - `update`: `{key, name, fields}` for a row whose fields differ (only the fields that differ);
 * - `add`: `{key, fields}` for a spot with no row (`fields` has every field and the `anchors` as JSON text, or null);
 * - `order`: the keys of the spots in the order the rows must have.
 */
export function planRows(rows, rowOf, spots) {
	const byName = new Map(rows.map((row) => [row.name, row]));
	const wanted = new Set();
	const plan = { remove: [], update: [], add: [], order: spots.map((spot) => spot.key) };
	for (const spot of spots) {
		const name = rowOf.get(spot.key);
		const row = name && byName.get(name);
		if (!row) {
			plan.add.push({ key: spot.key, fields: { ...Object.fromEntries(FIELDS.map((field) => [field, spot[field]])), anchors: spot.anchors ? JSON.stringify(spot.anchors) : null } });
			continue;
		}
		wanted.add(name);
		const fields = {};
		for (const field of FIELDS) {
			if (stored(row, field) !== spot[field]) fields[field] = spot[field];
		}
		if (Object.keys(fields).length) plan.update.push({ key: spot.key, name, fields });
	}
	plan.remove = rows.filter((row) => !wanted.has(row.name)).map((row) => row.name);
	return plan;
}
