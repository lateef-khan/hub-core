// License: MIT
// What Perspective lists (lib/perspective.js): `runs` and `items` (lib/duck.js) as two views, their columns named as a person
// reads them, a value the page already names (a run's kind, who started it) in words, durations in seconds. A column the user
// does not need is left out: each one's `span_id`. The trace id stays, as "Trace ID": a click on a row opens that run.
// The names are the user's language's, so a saved view (lib/views.js) holds them as they were when it was saved.
import { __ } from "../../../shared/i18n.js";
import { CALL } from "./duck.js";
import { kindLabels, startedByLabels } from "./runs.js";

// The two views, by the name Perspective gives them.
export const RUNS = "memory.shown_runs";
export const ITEMS = "memory.shown_items";

// The column of a row's trace id, in both views.
export const traceIdColumn = () => __("Trace ID");

// The statements that make the two views. `runs` and `items` must be there; when they are made again, the views read the
// new ones.
export function shownViews() {
	const kinds = kindLabels();
	const kind = `CASE WHEN kind = ${text(CALL)} THEN ${text(kinds.call)} ELSE ${text(kinds.job)} END`;
	const startedBy = `CASE started_by ${Object.entries(startedByLabels())
		.map(([value, label]) => `WHEN ${text(value)} THEN ${text(label)}`)
		.join(" ")} END`;

	const runs = [
		["start_time", __("Start time")],
		["end_time", __("End time")],
		[kind, __("Kind")],
		["operation", __("Operation")],
		["failed", __("Failed")],
		["error_type", __("Error type")],
		["duration_us / 1000000", __("Duration (s)")],
		["wait_us / 1000000", __("Wait (s)")],
		["scheduled", __("Scheduled")],
		[startedBy, __("Started by")],
		["http_method", __("HTTP method")],
		["http_route", __("HTTP route")],
		["http_status", __("HTTP status")],
		["body_size", __("Answer size (bytes)")],
		["refused", __("Refused")],
		["items", __("Items")],
		["failed_items", __("Failed items")],
		["service_name", __("Service")],
		["service_version", __("Service version")],
		["service_namespace", __("Service namespace")],
		["deployment_environment_name", __("Environment")],
		["request_id", __("Request ID")],
		["trace_id", traceIdColumn()],
	];

	return [
		`CREATE OR REPLACE VIEW ${RUNS} AS SELECT ${select(runs)} FROM memory.runs`,
		`CREATE OR REPLACE VIEW ${ITEMS} AS SELECT ${select(itemColumns())} FROM memory.items`,
	];
}

// The names of the columns of `ITEMS`: a view's own column over it must have another name.
export function itemColumnNames() {
	return itemColumns().map(([, name]) => name);
}

function itemColumns() {
	return [
		["item", __("Item")],
		["operation", __("Operation")],
		["start_time", __("Start time")],
		["end_time", __("End time")],
		["duration_us / 1000000", __("Duration (s)")],
		["failed", __("Failed")],
		["error_type", __("Error type")],
		["attributes", __("Attributes")],
		["trace_id", traceIdColumn()],
	];
}

// A column name, quoted for SQL.
export function quoted(name) {
	return `"${name.replaceAll('"', '""')}"`;
}

function select(columns) {
	return columns.map(([sql, name]) => `${sql} AS ${quoted(name)}`).join(", ");
}

// A text as an SQL literal.
function text(value) {
	return `'${String(value).replaceAll("'", "''")}'`;
}
