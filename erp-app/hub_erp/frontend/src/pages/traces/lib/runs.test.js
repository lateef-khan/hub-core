import { describe, expect, it } from "vitest";

import { errorLogId } from "./runs.js";

describe("the Error Log of a run or a call", () => {
	it("is the framework's request id for a call, as the call's trace id is a hash", () => {
		expect(errorLogId({ kind: "call", trace_id: "9c0e5d1b2a3f44e5a6b7c8d9e0f1a2b3", request_id: "0f9e8d7c-6b5a-4938-8271-605f4e3d2c1b" })).toBe(
			"0f9e8d7c-6b5a-4938-8271-605f4e3d2c1b"
		);
	});

	it("is the monitor's uuid for a job run, whose trace id is that uuid with no dashes", () => {
		expect(errorLogId({ kind: "job", trace_id: "5b1c3e0a9f2d4c6b8a1e2f3d4c5b6a7e" })).toBe("5b1c3e0a-9f2d-4c6b-8a1e-2f3d4c5b6a7e");
	});

	it("is none for a call with no request id, or a run whose trace id is not a uuid", () => {
		expect(errorLogId({ kind: "call", trace_id: "9c0e5d1b2a3f44e5a6b7c8d9e0f1a2b3", request_id: null })).toBeNull();
		expect(errorLogId({ kind: "job", trace_id: "not-a-uuid" })).toBeNull();
	});
});
