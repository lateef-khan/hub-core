// License: MIT
// The views the page starts with (docs/erp-app/traces-views.md), each a Perspective viewer config, the same
// shape as a saved view's (lib/views.js). Five are fixed, over the columns of `runs` any span has (`fixedViews`). Three
// more are the ERP's own, over its extras, listed only when ERP rows are loaded (`erpViews`, `ERP_ROWS`). The others are
// made from the loaded data: one for each field the child spans carry (`ITEM_FIELDS`), so the code names no company's
// field. They name the columns as lib/columns.js does.
import { __ } from "../../../shared/i18n.js";
import { ITEMS, RUNS, itemColumnNames, quoted, traceIdColumn } from "./columns.js";
import { splitName } from "./format.js";
import { erpKindLabels } from "./runs.js";

// A field with more values than this is a free text, not something to count by: it gets no view.
const MAX_VALUES = 20;
// At most this many item views: the fields most items have.
const MAX_ITEM_VIEWS = 12;

// Each name of the loaded child spans, with each key of their attributes: how many child spans have it, and how many values
// it has. The fields most child spans have come first. Asked through `Duck.rows`, which makes `items` again first.
export const ITEM_FIELDS = `
	WITH pairs AS (
		SELECT item, unnest(map_keys(fields)) AS field, unnest(map_values(fields)) AS value
		FROM (SELECT item, from_json(attributes, '"MAP(VARCHAR, VARCHAR)"') AS fields FROM items)
	)
	SELECT item, field, count(*)::DOUBLE AS items, count(DISTINCT value)::DOUBLE AS "values"
	FROM pairs GROUP BY ALL ORDER BY items DESC, item, field`;

// Whether any ERP row is loaded: the ERP's views are listed only then. Asked through `Duck.rows`.
export const ERP_ROWS = "SELECT EXISTS (SELECT 1 FROM runs WHERE erp_kind IS NOT NULL) AS erp";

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

// The names the views over `runs` share, and the figures they count.
function runNames() {
	const names = {
		count: __("Traces"),
		failures: __("Failures"),
		duration: __("Duration (s)"),
		wait: __("Wait (s)"),
		service: __("Service"),
		kind: __("Kind"),
		erpKind: __("ERP kind"),
		start: __("Start time"),
		week: __("Week"),
		day: __("Day"),
	};
	// Failures is a number (1 or 0), so its sum is shown as a count, which a true or false column's is not.
	const figures = {
		[names.count]: quoted(traceIdColumn()),
		[names.failures]: `CASE WHEN ${quoted(__("Failed"))} THEN 1 ELSE 0 END`,
	};
	const summed = { [names.count]: "count", [names.failures]: "sum", [names.duration]: "p95", [names.wait]: "p95" };
	return { ...names, figures, summed, grid: { plugin: "Datagrid", table: RUNS, expressions: figures } };
}

// The fixed views, over `runs`: one row per trace, its first entry span, whoever sent it.
export function fixedViews() {
	const { count, failures, duration, service, kind, start, week, day, figures, summed, grid } = runNames();

	return [
		{
			id: "summary",
			name: __("Summary"),
			config: { ...grid, group_by: [service, kind], columns: [count, failures, duration], aggregates: summed },
		},
		{
			id: "traces-a-week",
			name: __("Traces a week"),
			config: {
				plugin: "Y Bar",
				table: RUNS,
				expressions: { [count]: figures[count], [week]: weekSql(quoted(start)) },
				group_by: [week],
				split_by: [service],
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
				columns: [count, failures, duration],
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
				split_by: [service],
				columns: [count],
				aggregates: { [count]: "count" },
				filter: [[__("Failed"), "==", true]],
			},
		},
		{
			id: "trace-list",
			name: __("Trace list"),
			config: {
				plugin: "Datagrid",
				table: RUNS,
				columns: [
					start,
					service,
					kind,
					__("Operation"),
					__("Failed"),
					__("Error type"),
					duration,
					__("Child spans"),
					__("HTTP status"),
					traceIdColumn(),
				],
				sort: [[start, "desc"]],
			},
		},
	];
}

// The ERP's own views, over its extras on its rows of `runs`: its job runs and API calls, how long the jobs waited, and
// who started each.
export function erpViews() {
	const { count, failures, duration, wait, erpKind, summed, grid } = runNames();
	const erpRows = [erpKind, "is not null", null];

	return [
		{
			id: "erp-summary",
			name: __("Summary by ERP kind"),
			config: { ...grid, group_by: [erpKind], columns: [count, failures, duration, wait], aggregates: summed, filter: [erpRows] },
		},
		{
			id: "job-wait",
			name: __("Job wait"),
			config: {
				...grid,
				group_by: [__("Operation")],
				columns: [count, wait],
				aggregates: { [count]: "count", [wait]: "p95" },
				filter: [[erpKind, "==", erpKindLabels().job]],
				sort: [[wait, "desc"]],
			},
		},
		{
			id: "started-by",
			name: __("Started by"),
			config: {
				...grid,
				group_by: [erpKind, __("Started by")],
				columns: [count, failures],
				aggregates: summed,
				filter: [erpRows],
			},
		},
	];
}

// One view for each field of `fields` (rows of `ITEM_FIELDS`) worth counting by: the child spans of its name a day, split by
// the field's value, in words. A field gets none when it has one value, more than `MAX_VALUES`, or a value of its own on each
// child span (an id). The split column is named after the field, or, when a column of `ITEMS` or the view's other columns has
// that name (`error.type` is "Error type"), "Error type value".
export function itemViews(fields) {
	const count = __("Child spans");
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
						[count]: quoted(__("Span name")),
						[day]: daySql(quoted(__("Start time"))),
						[split]: wordsSql(`(${quoted(__("Attributes"))} ->> ${jsonPath(field)})`),
					},
					group_by: [day],
					split_by: [split],
					columns: [count],
					aggregates: { [count]: "count" },
					filter: [[__("Span name"), "==", item]],
				},
			};
		});
}

// A span name as a person reads it: `acme_custom.mail.draft_reply` is "Draft reply".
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
