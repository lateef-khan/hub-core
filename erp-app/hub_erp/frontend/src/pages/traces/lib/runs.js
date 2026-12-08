// License: MIT
// How the Traces page names a span's kind, the ERP's own kinds and who started an ERP run or call, and finds the Error Log
// of an ERP run or call.
import { __ } from "../../../shared/i18n.js";
import { CALL, JOB } from "./duck.js";

const UUID_HEX = /^([0-9a-f]{8})([0-9a-f]{4})([0-9a-f]{4})([0-9a-f]{4})([0-9a-f]{12})$/;

// Each OpenTelemetry span kind (`SpanKind`, the `kind` column) in words.
export function spanKindLabels() {
	return {
		0: __("Unspecified"),
		1: __("Internal"),
		2: __("Server"),
		3: __("Client"),
		4: __("Producer"),
		5: __("Consumer"),
	};
}

// Each `started_by` of an ERP row of the `runs` view (lib/duck.js) as the page says it.
export function startedByLabels() {
	return {
		scheduler: __("Scheduler"),
		enqueued: __("Enqueued"),
		token: __("API key"),
		basic: __("API key"),
		bearer: __("OAuth"),
		guest: __("Guest"),
		session: __("Desk session"),
	};
}

export function startedByLabel(value) {
	return startedByLabels()[value] ?? "—";
}

// Each `erp_kind` of an ERP row of the `runs` view as the page says it.
export function erpKindLabels() {
	return { [JOB]: __("Job run"), [CALL]: __("API call") };
}

// The `trace_id` an Error Log of an ERP run or call has: the framework's monitor uuid. A job run's trace id is that uuid
// with no dashes; a call keeps it as `hub_core.request_id`, since its trace id is a hash (traces/convert.py). Null for
// any other row, and when there is none.
export function errorLogId(run) {
	if (run.erp_kind === CALL) return run.request_id || null;
	if (run.erp_kind !== JOB) return null;

	const parts = UUID_HEX.exec(run.trace_id || "");
	return parts ? parts.slice(1).join("-") : null;
}
