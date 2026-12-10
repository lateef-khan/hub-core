// License: MIT
import { __ } from "../../../shared/i18n.js";
import { erpKindLabels, spanKindLabels, startedByLabels } from "./runs.js";

export const RUNS = "memory.shown_runs";
export const ITEMS = "memory.shown_items";
export const SPANS = "memory.shown_spans";

export const traceIdColumn = () => __("Trace ID");

export function shownViews() {
	const select = (columns) => columns.map(([key, label, sql = key]) => `${sql} AS ${quoted(label)}`).join(", ");
	return [
		`CREATE OR REPLACE VIEW ${RUNS} AS SELECT ${select(runColumns())} FROM memory.runs`,
		`CREATE OR REPLACE VIEW ${ITEMS} AS SELECT ${select(itemColumns())} FROM memory.items`,
		`CREATE OR REPLACE VIEW ${SPANS} AS SELECT ${select(spanColumns())} FROM memory.range_spans`,
	];
}

export function columnLabels(table) {
	const columns = { [RUNS]: runColumns, [ITEMS]: itemColumns, [SPANS]: spanColumns }[table];
	return new Map(columns ? columns().map(([key, label]) => [key, label]) : []);
}

function columnWords(table) {
	const columns = { [RUNS]: runColumns, [ITEMS]: itemColumns, [SPANS]: spanColumns }[table];
	return new Map(columns ? columns().flatMap(([key, , , words]) => (words ? [[key, words]] : [])) : []);
}

export function itemColumnNames() {
	return [...columnLabels(ITEMS).values()];
}

export function savedConfig(config) {
	const labels = columnLabels(config.table);
	const toKeys = [...columnWords(config.table)].map(([key, words]) => [
		labels.get(key),
		new Map(Object.entries(words).reverse().map(([value, word]) => [word, value])),
	]);
	return renamed(config, new Map([...labels].map(([key, label]) => [label, key])), new Map(toKeys));
}

export function shownConfig(config) {
	const toWords = [...columnWords(config.table)].map(([key, words]) => [key, new Map(Object.entries(words))]);
	return renamed(config, columnLabels(config.table), new Map(toWords));
}

function renamed(config, names, values) {
	const own = new Set(Object.keys(config.expressions ?? {}));
	const name = (column) => (typeof column === "string" && !own.has(column) && names.has(column) ? names.get(column) : column);
	const value = (column, found) => {
		const mapped = typeof column === "string" && !own.has(column) ? values.get(column) : undefined;
		const one = (item) => (mapped?.has(item) ? mapped.get(item) : item);
		return Array.isArray(found) ? found.map(one) : one(found);
	};
	const list = (columns) => (Array.isArray(columns) ? columns.map(name) : columns);
	const firsts = (rows) => (Array.isArray(rows) ? rows.map((row) => (Array.isArray(row) ? [name(row[0]), ...row.slice(1)] : row)) : rows);
	const filters = (rows) =>
		Array.isArray(rows)
			? rows.map((row) => (Array.isArray(row) && row.length > 2 ? [name(row[0]), row[1], value(row[0], row[2]), ...row.slice(3)] : row))
			: rows;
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
		filter: filters,
		aggregates: keys,
		columns_config: keys,
		expressions: (expressions) =>
			expressions && typeof expressions === "object"
				? Object.fromEntries(Object.entries(expressions).map(([key, value]) => [key, sql(value)]))
				: expressions,
	};
	return Object.fromEntries(Object.entries(config).map(([key, value]) => [key, changed[key] ? changed[key](value) : value]));
}

function worded(key, label, column, words) {
	const sql = `CASE ${column} ${Object.entries(words)
		.map(([value, word]) => `WHEN ${text(value)} THEN ${text(word)}`)
		.join(" ")} END`;
	return [key, label, sql, words];
}

const kindColumn = () => worded("kind", __("Kind"), "CAST(kind AS VARCHAR)", spanKindLabels());

function runColumns() {
	return [
		["start_time", __("Start time")],
		["end_time", __("End time")],
		["service_name", __("Service")],
		kindColumn(),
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
		worded("erp_kind", __("ERP kind"), "erp_kind", erpKindLabels()),
		["wait_us", __("Wait (s)"), "wait_us / 1000000"],
		["scheduled", __("Scheduled")],
		worded("started_by", __("Started by"), "started_by", startedByLabels()),
		["request_id", __("Request ID")],
		["trace_id", traceIdColumn()],
	];
}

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

function spanColumns() {
	return [
		["start_time", __("Start time")],
		["end_time", __("End time")],
		["service_name", __("Service")],
		kindColumn(),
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

export function quoted(name) {
	return `"${name.replaceAll('"', '""')}"`;
}

function text(value) {
	return `'${String(value).replaceAll("'", "''")}'`;
}
