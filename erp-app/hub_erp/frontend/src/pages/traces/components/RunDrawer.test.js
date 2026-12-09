import { describe, expect, it } from "vitest";

import { fakeHost, mountWith } from "../../../shared/test-support.js";
import RunDrawer from "./RunDrawer.vue";

const STARTED = Date.parse("2026-12-03T09:00:00Z");

function failedRun(changes) {
	return {
		trace_id: "cccccccccccccccccccccccccccccccc",
		span_id: "d9cf8d938b425553",
		kind: 5,
		erp_kind: null,
		operation: "orders process",
		name: "orders process",
		started: STARTED,
		ended: STARTED + 1000,
		failed: true,
		error_type: "KeyError",
		duration_us: 1e6,
		started_by: null,
		service_name: "order-worker",
		...changes,
	};
}

const spanOf = (run, events = []) => [{ span_id: run.span_id, parent_span_id: "00f067aa0ba902b7", name: run.name, started: run.started, ended: run.ended, status_code: 2, attributes: {}, events }];

describe("the drawer of a trace", () => {
	it("shows a failed span of another system by its span kind and exception event, with no Error Log or ERP starter", async () => {
		const run = failedRun();
		const events = [{ time: STARTED, name: "exception", attributes: { "exception.type": "KeyError" } }];
		const wrapper = await mountWith(RunDrawer, fakeHost(), { run, spans: spanOf(run, events) });

		const text = wrapper.text();
		expect(text).toContain("Consumer");
		expect(text).not.toContain("Job run");
		expect(text).not.toContain("Enqueued");
		expect(text).not.toContain("Error Log");
		expect(wrapper.find("[data-error-log]").exists()).toBe(false);
		expect(wrapper.get("[data-events]").text()).toContain("exception.type: KeyError");
		wrapper.unmount();
	});

	it("links a failed ERP job run to its Error Log, by the monitor's uuid", async () => {
		const run = failedRun({ trace_id: "5b1c3e0a9f2d4c6b8a1e2f3d4c5b6a7e", erp_kind: "job", started_by: "enqueued" });
		const wrapper = await mountWith(RunDrawer, fakeHost(), { run, spans: spanOf(run) });

		expect(wrapper.text()).toContain("Job run");
		expect(wrapper.text()).toContain("Enqueued");
		await wrapper.get("[data-error-log]").trigger("click");
		expect(wrapper.emitted("error-log")).toEqual([["5b1c3e0a-9f2d-4c6b-8a1e-2f3d4c5b6a7e"]]);
		wrapper.unmount();
	});
});
