// License: MIT
// What Perspective lists (lib/perspective.js): `runs`, `items` and `range_spans` (lib/duck.js) as three views, their columns
// named as a person reads them, a value the page already names (a span's kind, the ERP's kind, who started an ERP run) in
// words, durations in seconds. A column the user does not need is left out: a trace's and a child span's `span_id`. The trace
// id stays, as "Trace ID": a click on a row opens that trace. The names are the user's language's. A saved view (lib/views.js)
// keeps each column by its key, the name its table gives it, so it opens after the language changes.
import { __ } from "../../../shared/i18n.js";
import { erpKindLabels, spanKindLabels, startedByLabels } from "./runs.js";

// The three views, by the name Perspective gives them.
export const RUNS = "memory.shown_runs";
export const ITEMS = "memory.shown_items";
export const SPANS = "memory.shown_spans";

// The column of a row's trace id, in every view.
export const traceIdColumn = () => __("Trace ID");

// The statements that make the views. `runs`, `items` and `range_spans` must be there; when they are made again, the views
// read the new ones.
export function shownViews() {
	const select = (columns) => columns.map(([key, label, sql = key]) => `${sql} AS ${quoted(label)}`).join(", ");
	return [
		`CREATE OR REPLACE VIEW ${RUNS} AS SELECT ${select(runColumns())} FROM memory.runs`,
		`CREATE OR REPLACE VIEW ${ITEMS} AS SELECT ${select(itemColumns())} FROM memory.items`,
		`CREATE OR REPLACE VIEW ${SPANS} AS SELECT ${select(spanColumns())} FROM memory.range_spans`,
	];
}

// Each column of a view (`RUNS`, `ITEMS` or `SPANS`) by its key, the name its table gives it, to its name in words.
export function columnLabels(table) {
	const columns = { [RUNS]: runColumns, [ITEMS]: itemColumns, [SPANS]: spanColumns }[table];
	return new Map(columns ? columns().map(([key, label]) => [key, label]) : []);
}

// The names of the columns of `ITEMS`: a view's own column over it must have another name.
export function itemColumnNames() {
	return [...columnLabels(ITEMS).values()];
}

// A Perspective config as a saved view keeps it: each column by its key, so it opens in any language.
export function savedConfig(config) {
	return renamed(config, new Map([...columnLabels(config.table)].map(([key, label]) => [label, key])));
}

// A saved view's config as Perspective shows it: each column by its name in words, in the user's language now.
export function shownConfig(config) {
	return renamed(config, columnLabels(config.table));
}

// The config with each column named by `names` (from, to): in its lists, its sorts, filters, aggregates and column
// settings, and inside its new columns' SQL. A new column's own name stays.
function renamed(config, names) {
	const own = new Set(Object.keys(config.expressions ?? {}));
	const name = (column) => (typeof column === "string" && !own.has(column) && names.has(column) ? names.get(column) : column);
	const list = (columns) => (Array.isArray(columns) ? columns.map(name) : columns);
	const firsts = (rows) => (Array.isArray(rows) ? rows.map((row) => (Array.isArray(row) ? [name(row[0]), ...row.slice(1)] : row)) : rows);
	const keys = (object) => (object && typeof object === "object" ? Object.fromEntries(Object.entries(object).map(([key, value]) => [name(key), value])) : object);
	const sql = (expression) =>
		typeof expression === "string"
			? expression.replaceAll(/'(?:[^']|'')*'|"((?:[^"]|"")*)"/g, (found, column) =>
					column === undefined ? found : quoted(name(column.replaceAll('""', '"'))),
				)
			: expression;
	const changed = {
		columns: list,
		group_by: list,
		split_by: list,
		sort: firsts,
		filter: firsts,
		aggregates: keys,
		columns_config: keys,
		expressions: (expressions) =>
			expressions && typeof expressions === "object"
				? Object.fromEntries(Object.entries(expressions).map(([key, value]) => [key, sql(value)]))
				: expressions,
	};
	return Object.fromEntries(Object.entries(config).map(([key, value]) => [key, changed[key] ? changed[key](value) : value]));
}

// A column of numbers to its words, in SQL.
function inWords(column, labels) {
	return `CASE ${column} ${Object.entries(labels)
		.map(([value, label]) => `WHEN ${text(value)} THEN ${text(label)}`)
		.join(" ")} END`;
}

// The span kind in words. The kind is a number; its key is matched as text.
const kindSql = () => inWords("CAST(kind AS VARCHAR)", spanKindLabels());

// Each column of `RUNS`: its key, its name in words, and its SQL over `runs` when that is not the key. The ERP's extras
// (ERP kind, wait, scheduled, started by, request id) are empty on any other row.
function runColumns() {
	return [
		["start_time", __("Start time")],
		["end_time", __("End time")],
		["service_name", __("Service")],
		["kind", __("Kind"), kindSql()],
		["operation", __("Operation")],
		["failed", __("Failed")],
		["error_type", __("Error type")],
		["duration_us", __("Duration (s)"), "duration_us / 1000000"],
		["http_method", __("HTTP method")],
		["http_route", __("HTTP route")],
		["http_status", __("HTTP status")],
		["body_size", __("Answer size (bytes)")],
		["refused", __("Refused")],
		["items", __("Child spans")],
		["failed_items", __("Failed child spans")],
		["name", __("Span name")],
		["service_version", __("Service version")],
		["service_namespace", __("Service namespace")],
		["deployment_environment_name", __("Environment")],
		["scope_name", __("Scope")],
		["erp_kind", __("ERP kind"), inWords("erp_kind", erpKindLabels())],
		["wait_us", __("Wait (s)"), "wait_us / 1000000"],
		["scheduled", __("Scheduled")],
		["started_by", __("Started by"), inWords("started_by", startedByLabels())],
		["request_id", __("Request ID")],
		["trace_id", traceIdColumn()],
	];
}

// Each column of `ITEMS`, as `runColumns`.
function itemColumns() {
	return [
		["item", __("Span name")],
		["operation", __("Operation")],
		["start_time", __("Start time")],
		["end_time", __("End time")],
		["duration_us", __("Duration (s)"), "duration_us / 1000000"],
		["failed", __("Failed")],
		["error_type", __("Error type")],
		["attributes", __("Attributes")],
		["trace_id", traceIdColumn()],
	];
}

// Each column of `SPANS`, as `runColumns`: every span that starts in the range, also one whose parent is not loaded.
function spanColumns() {
	return [
		["start_time", __("Start time")],
		["end_time", __("End time")],
		["service_name", __("Service")],
		["kind", __("Kind"), kindSql()],
		["name", __("Span name")],
		["operation", __("Operation")],
		["failed", __("Failed")],
		["error_type", __("Error type")],
		["duration_us", __("Duration (s)"), "duration_us / 1000000"],
		["attributes", __("Attributes")],
		["events", __("Events")],
		["links", __("Links")],
		["resource_attributes", __("Resource attributes")],
		["service_version", __("Service version")],
		["service_namespace", __("Service namespace")],
		["deployment_environment_name", __("Environment")],
		["scope_name", __("Scope")],
		["scope_version", __("Scope version")],
		["parent_span_id", __("Parent span ID")],
		["span_id", __("Span ID")],
		["trace_id", traceIdColumn()],
	];
}

// A column name, quoted for SQL.
export function quoted(name) {
	return `"${name.replaceAll('"', '""')}"`;
}

// A text as an SQL literal.
function text(value) {
	return `'${String(value).replaceAll("'", "''")}'`;
}
