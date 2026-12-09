// @vitest-environment node
import * as perspective from "@perspective-dev/client";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

import { connect } from "./perspective.js";
import { duckWith } from "./test-duck.js";

let served;

beforeAll(async () => {
	const duck = await duckWith([]);
	await duck.freshRuns();
	served = await connect(perspective.wasmModule, duck);
});

afterAll(() => served?.close());

describe("the page's Perspective server", () => {
	it("answers the viewer's request to stop its hosted-tables updates, with no error in the console", async () => {
		const errors = vi.spyOn(console, "error").mockImplementation(() => {});
		try {
			const id = await served.client.on_hosted_tables_update(() => {});

			await expect(served.client.remove_hosted_tables_update(id)).resolves.toBeUndefined();
			expect(errors.mock.calls.flat().join(" ")).not.toContain("RemoveHostedTablesUpdateReq");
		} finally {
			errors.mockRestore();
		}
	});
});
