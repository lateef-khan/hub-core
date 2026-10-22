import { describe, expect, it, vi } from "vitest";
import { stepRequest, takeStep } from "./steps.js";

describe("stepRequest", () => {
	it("makes a claim from the open case of the unit", () => {
		expect(stepRequest({ action: "make_claim", issue: "ISS-1" }, "F85-JA-0001")).toEqual({
			method: "hub_erp.service.claims.make_warranty_claim",
			args: { source_name: "ISS-1" },
		});
	});

	it("starts an RMA from the unit", () => {
		expect(stepRequest({ action: "start_rma" }, "E35-JA-0007")).toEqual({
			method: "hub_erp.service.rma.actions.make_rma",
			args: { source_doctype: "Serial No", source_name: "E35-JA-0007" },
		});
	});

	it("refuses a step it does not know", () => {
		expect(() => stepRequest({ action: "delete_everything" }, "F85-JA-0001")).toThrow("Unknown step");
	});
});

describe("takeStep", () => {
	it("opens the draft the server made, and nothing else", async () => {
		const draft = { doctype: "Warranty Claim", name: "new-warranty-claim-1" };
		const call = vi.fn().mockResolvedValue(draft);
		const open = vi.fn();
		await takeStep({ action: "make_claim", issue: "ISS-1" }, "F85-JA-0001", { call, open });
		expect(call).toHaveBeenCalledOnce();
		expect(open).toHaveBeenCalledWith(draft);
	});

	it("opens nothing when the server refuses", async () => {
		const open = vi.fn();
		await expect(takeStep({ action: "start_rma" }, "E35-JA-0007", { call: () => Promise.reject(new Error("no")), open })).rejects.toThrow("no");
		expect(open).not.toHaveBeenCalled();
	});
});
