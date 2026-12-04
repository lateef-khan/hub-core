// License: MIT
// One job's items per day (or week), stacked by the values of one field (docs/erp-app/job-events-items.md).
// The field is a key of the items' `attributes`, as the job wrote it, or one of the two fields every item has: its result and
// its item name. Hub Core knows no job's keys: the page lists the ones the loaded items have (duck.js `itemFields`).
import { __ } from "../../../shared/i18n.js";

// The two fields every item has. An attribute key never starts with ":".
export const RESULT = ":result";
export const NAME = ":name";

// The buckets past the values that get a color: the rest of the values, and the items with no value for the field.
export const OTHER = ":other";
export const NO_VALUE = ":none";

// How many values get a color of their own before the rest go to Other: with Other and (no value), the chart palette's 10.
export const COLORED = 8;

export function fieldLabel(field) {
	if (field === RESULT) return __("Result");
	if (field === NAME) return __("Item name");
	return field;
}

// `rows` are duck.js `itemsPerPeriod`'s: `{ period, bucket, n }`, and a row with no bucket for a period with no item.
// `values` are a saved view's (lib/views.js). `colors` is the chart palette; `grey` is the color of (no value).
// Gives the chart's series (`s0`, `s1`, … in stack order) with their label, color and item count, one data row a period,
// and the total.
export function breakdown(rows, { field, values = [], colors, grey }) {
	const counts = new Map();
	for (const row of rows) if (row.bucket !== null && row.bucket !== undefined) counts.set(row.bucket, (counts.get(row.bucket) ?? 0) + row.n);

	const total = [...counts.values()].reduce((sum, n) => sum + n, 0);
	const kept = new Map(values.map((entry, index) => [entry.value, { ...entry, index }]));
	const rank = (value) => kept.get(value)?.index ?? Infinity;
	const plain = [...counts.keys()]
		.filter((value) => value !== OTHER && value !== NO_VALUE)
		.sort((a, b) => rank(a) - rank(b) || counts.get(b) - counts.get(a) || a.localeCompare(b));
	const order = [...plain, ...[OTHER, NO_VALUE].filter((value) => counts.has(value))];

	const series = order.map((value, index) => ({
		key: `s${index}`,
		value,
		label: kept.get(value)?.label || defaultLabel(field, value),
		color: kept.get(value)?.color || defaultColor(field, value, index, { colors, grey }),
		items: counts.get(value),
		share: total ? counts.get(value) / total : 0,
	}));
	const keyOf = new Map(series.map((entry) => [entry.value, entry.key]));

	const periods = new Map();
	for (const row of rows) {
		if (!periods.has(row.period)) periods.set(row.period, Object.fromEntries([["period", row.period], ...series.map((entry) => [entry.key, 0])]));
		if (keyOf.has(row.bucket)) periods.get(row.period)[keyOf.get(row.bucket)] += row.n;
	}

	return { series, data: [...periods.values()], total };
}

// Other takes the palette's ninth color, which is red: so does a failed item, as Result has no Other.
function defaultColor(field, value, index, { colors, grey }) {
	if (value === NO_VALUE) return grey;
	if (value === OTHER || (field === RESULT && value === "failed")) return colors[COLORED];
	return colors[index];
}

function defaultLabel(field, value) {
	if (value === OTHER) return __("Other");
	if (value === NO_VALUE) return __("(no value)");
	if (field === RESULT) return value === "failed" ? __("Failed") : __("OK");
	return value;
}
