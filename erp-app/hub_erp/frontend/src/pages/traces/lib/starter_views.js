// License: MIT
// The views the page starts with (docs/erp-app/traces-views.md), each a Perspective viewer config, the same
// shape as a saved view's (lib/views.js). Five are fixed, over the columns of `runs` every company has. The others are made
// from the loaded data: one for each field the items carry (`ITEM_FIELDS`), so the code names no company's field.
import { __ } from "../../../shared/i18n.js";
import { splitName } from "./format.js";
import { ITEMS, RUNS } from "./perspective.js";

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

// The fixed views, over `runs`.
export function fixedViews() {
	const count = __("Runs and calls");
	const failed = __("Failed");
	const duration = __("Duration (s)");
	const wait = __("Wait (s)");
	// The UTC day or week a run started on, as a date: Perspective shows a date as it is, and a moment in the browser's own
	// time.
	const week = __("Week");
	const day = __("Day");
	// The run's figures, in seconds: each fixed view takes the ones it shows. Failed is a number (1 or 0), so its sum is
	// shown as a count, which a true or false column's is not.
	const figures = {
		[count]: '"trace_id"',
		[failed]: 'CASE WHEN "failed" THEN 1 ELSE 0 END',
		[duration]: '"duration_us" / 1000000',
		[wait]: '"wait_us" / 1000000',
	};
	const summed = { [count]: "count", [failed]: "sum", [duration]: "p95", [wait]: "p95" };
	const grid = { plugin: "Datagrid", table: RUNS, expressions: figures };

	return [
		{
			id: "summary",
			name: __("Summary"),
			config: { ...grid, group_by: ["kind"], columns: [count, failed, duration, wait], aggregates: summed },
		},
		{
			id: "runs-a-week",
			name: __("Runs a week"),
			config: {
				plugin: "Y Bar",
				table: RUNS,
				expressions: { [count]: figures[count], [week]: `CAST(date_trunc('week', "start_time") AS DATE)` },
				group_by: [week],
				split_by: ["kind"],
				columns: [count],
				aggregates: { [count]: "count" },
			},
		},
		{
			id: "by-operation",
			name: __("By operation"),
			config: {
				...grid,
				group_by: ["operation"],
				columns: [count, failed, duration, wait],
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
				expressions: { [count]: figures[count], [day]: `CAST("start_time" AS DATE)` },
				group_by: [day],
				split_by: ["kind"],
				columns: [count],
				aggregates: { [count]: "count" },
				filter: [["failed", "==", true]],
			},
		},
		{
			id: "run-list",
			name: __("Run list"),
			config: {
				...grid,
				columns: ["start_time", "kind", "operation", "failed", "error_type", duration, wait, "items", "started_by", "http_status", "trace_id"],
				sort: [["start_time", "desc"]],
			},
		},
	];
}

// One view for each field of `fields` (rows of `ITEM_FIELDS`) worth counting by: the items of its item name a day, split by
// the field's value. A field gets none when it has one value, more than `MAX_VALUES`, or a value of its own on each item
// (an id).
export function itemViews(fields) {
	const count = __("Items");
	const day = __("Day");

	return fields
		.filter((row) => row.values >= 2 && row.values <= MAX_VALUES && row.values < row.items)
		.slice(0, MAX_ITEM_VIEWS)
		.map(({ item, field }) => {
			const label = fieldLabel(field);
			return {
				id: `item:${item}:${field}`,
				name: __("{0} by {1}", [itemLabel(item), label.toLowerCase()]),
				config: {
					plugin: "Y Bar",
					table: ITEMS,
					expressions: { [count]: '"span_id"', [day]: `CAST("start_time" AS DATE)`, [label]: `"attributes" ->> ${jsonPath(field)}` },
					group_by: [day],
					split_by: [label],
					columns: [count],
					aggregates: { [count]: "count" },
					filter: [["item", "==", item]],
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

// A JSON path to one key, as an SQL literal: the key may hold dots.
function jsonPath(key) {
	const quoted = JSON.stringify(key);
	return `'$.${quoted.replaceAll("'", "''")}'`;
}
