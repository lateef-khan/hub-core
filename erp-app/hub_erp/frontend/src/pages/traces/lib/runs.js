// License: MIT
// How the Traces page names who started a run or a call, and finds its Error Log.
import { __ } from "../../../shared/i18n.js";
import { CALL, JOB } from "./duck.js";

const UUID_HEX = /^([0-9a-f]{8})([0-9a-f]{4})([0-9a-f]{4})([0-9a-f]{4})([0-9a-f]{12})$/;

// Each `started_by` of the `runs` table (lib/duck.js) as the page says it.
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

// Each `kind` of the `runs` table as the page says it.
export function kindLabels() {
	return { [JOB]: __("Job run"), [CALL]: __("API call") };
}

// The `trace_id` an Error Log of this run or call has: the framework's monitor uuid. A job run's trace id is that uuid
// with no dashes; a call keeps it as `hub_core.request_id`, since its trace id is a hash (traces/convert.py). Null when
// there is none.
export function errorLogId(run) {
	if (run.kind === CALL) return run.request_id || null;

	const parts = UUID_HEX.exec(run.trace_id || "");
	return parts ? parts.slice(1).join("-") : null;
}
