// License: MIT
// The views the page starts with (docs/erp-app/traces-views.md), each a Perspective viewer config, the same
// shape as a saved view's (lib/views.js). Five are fixed, over the columns of `runs` every company has. The others are made
// from the loaded data: one for each field the items carry (`ITEM_FIELDS`), so the code names no company's field. They
// name the columns as lib/columns.js does.
import { __ } from "../../../shared/i18n.js";
import { ITEMS, RUNS, itemColumnNames, quoted, traceIdColumn } from "./columns.js";
import { splitName } from "./format.js";

// A field with more values than this is a free text, not something to count by: it gets no view.
const MAX_VALUES = 20;
// At most this many item views: the fields most items have.
const MAX_ITEM_VIEWS = 12;

// Each item name of the loaded items, with each key of their attributes: how many items have it, and how many values it has.
// The fields most items have come first. Asked through `Duck.rows`, which makes `items` again first.
export const ITEM_FIELDS = `
	WITH pairs AS (
		SELECT item, unnest(map_keys(fields)) AS field, unnest(map_values(fields)) AS value
		FROM (SELECT item, from_json(attributes, '"MAP(VARCHAR, VARCHAR)"') AS fields FROM items)
	)
	SELECT item, field, count(*)::DOUBLE AS items, count(DISTINCT value)::DOUBLE AS "values"
	FROM pairs GROUP BY ALL ORDER BY items DESC, item, field`;

// The UTC day a moment is in, and the UTC week, which starts on Monday (ISO 8601, and DuckDB's `date_trunc`), each as
// its first day's date in text: "2026-12-07". Every view groups by these, so a day or a week is the same everywhere on
// the page. Text, not a date: a chart shows a date on a time axis, in the browser's own time, with marks of its own
// choosing, so the bars of a week were marked with days that are not where the weeks start.
export function daySql(moment) {
	return `strftime(${moment}, '%Y-%m-%d')`;
}

export function weekSql(moment) {
	return `strftime(date_trunc('week', ${moment}), '%Y-%m-%d')`;
}

// The fixed views, over `runs`.
export function fixedViews() {
	const count = __("Runs and calls");
	const failures = __("Failures");
	const duration = __("Duration (s)");
	const wait = __("Wait (s)");
	const kind = __("Kind");
	const start = __("Start time");
	const week = __("Week");
	const day = __("Day");
	// Failures is a number (1 or 0), so its sum is shown as a count, which a true or false column's is not.
	const figures = {
		[count]: quoted(traceIdColumn()),
		[failures]: `CASE WHEN ${quoted(__("Failed"))} THEN 1 ELSE 0 END`,
	};
	const summed = { [count]: "count", [failures]: "sum", [duration]: "p95", [wait]: "p95" };
	const grid = { plugin: "Datagrid", table: RUNS, expressions: figures };

	return [
		{
			id: "summary",
			name: __("Summary"),
			config: { ...grid, group_by: [kind], columns: [count, failures, duration, wait], aggregates: summed },
		},
		{
			id: "runs-a-week",
			name: __("Runs a week"),
			config: {
				plugin: "Y Bar",
				table: RUNS,
				expressions: { [count]: figures[count], [week]: weekSql(quoted(start)) },
				group_by: [week],
				split_by: [kind],
				columns: [count],
				aggregates: { [count]: "count" },
			},
		},
		{
			id: "by-operation",
			name: __("By operation"),
			config: {
				...grid,
				group_by: [__("Operation")],
				columns: [count, failures, duration, wait],
				aggregates: summed,
				sort: [[count, "desc"]],
			},
		},
		{
			id: "failures-a-day",
			name: __("Failures a day"),
			config: {
				plugin: "Y Bar",
				table: RUNS,
				expressions: { [count]: figures[count], [day]: daySql(quoted(start)) },
				group_by: [day],
				split_by: [kind],
				columns: [count],
				aggregates: { [count]: "count" },
				filter: [[__("Failed"), "==", true]],
			},
		},
		{
			id: "run-list",
			name: __("Run list"),
			config: {
				plugin: "Datagrid",
				table: RUNS,
				columns: [
					start,
					kind,
					__("Operation"),
					__("Failed"),
					__("Error type"),
					duration,
					wait,
					__("Items"),
					__("Started by"),
					__("HTTP status"),
					traceIdColumn(),
				],
				sort: [[start, "desc"]],
			},
		},
	];
}

// One view for each field of `fields` (rows of `ITEM_FIELDS`) worth counting by: the items of its item name a day, split by
// the field's value, in words. A field gets none when it has one value, more than `MAX_VALUES`, or a value of its own on each item
// (an id). The split column is named after the field, or, when a column of `ITEMS` or the view's other columns has that name
// (`error.type` is "Error type"), "Error type value".
export function itemViews(fields) {
	const count = __("Items");
	const day = __("Day");
	const taken = new Set([...itemColumnNames(), count, day]);

	return fields
		.filter((row) => row.values >= 2 && row.values <= MAX_VALUES && row.values < row.items)
		.slice(0, MAX_ITEM_VIEWS)
		.map(({ item, field }) => {
			const label = fieldLabel(field);
			const split = taken.has(label) ? __("{0} value", [label]) : label;
			return {
				id: `item:${item}:${field}`,
				name: __("{0} by {1}", [itemLabel(item), label.toLowerCase()]),
				config: {
					plugin: "Y Bar",
					table: ITEMS,
					expressions: {
						[count]: quoted(__("Item")),
						[day]: daySql(quoted(__("Start time"))),
						[split]: wordsSql(`(${quoted(__("Attributes"))} ->> ${jsonPath(field)})`),
					},
					group_by: [day],
					split_by: [split],
					columns: [count],
					aggregates: { [count]: "count" },
					filter: [[__("Item"), "==", item]],
				},
			};
		});
}

// An item name as a person reads it: `acme_custom.mail.draft_reply` is "Draft reply".
export function itemLabel(item) {
	return words(splitName(item).short);
}

// A field as a person reads it: `acme.mail.outcome` is "Mail outcome", `error.type` "Error type". A key of three parts or
// more starts with whose it is (a company's or an app's name), which is left out.
export function fieldLabel(field) {
	const parts = field.split(".");
	return words((parts.length >= 3 ? parts.slice(1) : parts).join(" "));
}

function words(text) {
	const spaced = text.replaceAll(/[._]+/g, " ").trim();
	return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

// A value as a person reads it, in SQL: `no_reply_needed` is "No reply needed".
function wordsSql(value) {
	return `upper(left(${value}, 1)) || replace(substr(${value}, 2), '_', ' ')`;
}

// A JSON path to one key, as an SQL literal: the key may hold dots.
function jsonPath(key) {
	const json = JSON.stringify(key);
	return `'$.${json.replaceAll("'", "''")}'`;
}
