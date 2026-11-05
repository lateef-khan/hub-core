import { describe, expect, it } from "vitest";

import { finishArguments, finishProblem, hoursValid } from "./finish.js";

const SIGNATURE = "data:image/png;base64,iVBORw0KGgo=";
const job = { name: "TASK-1", show_hours: true };
const form = (values = {}) => ({
	completionStatus: "Fully Completed",
	workDone: "Replaced the belt",
	hours: "1.5",
	otherPartsUsed: "",
	customerNotPresent: false,
	notPresentReason: "",
	signedBy: "Jane Alvarez",
	signature: SIGNATURE,
	...values,
});

describe("hours on site", () => {
	it.each(["0.25", "1.5", "8", "23.75", "24", 2, "2.0"])("accepts %s: more than none, at most a day, in quarter hours", (hours) => {
		expect(hoursValid(hours)).toBe(true);
	});

	it.each(["", "  ", null, undefined, "0", "-1", "0.1", "1.3", "24.25", "25", "abc"])("refuses %s", (hours) => {
		expect(hoursValid(hours)).toBe(false);
	});
});

describe("what is missing from the Finish form", () => {
	it("is nothing for a complete form", () => {
		expect(finishProblem(job, form())).toBe("");
	});

	it("names the first missing part, in the order the form asks", () => {
		expect(finishProblem(job, form({ completionStatus: "" }))).toBe("Choose how the job ended.");
		expect(finishProblem(job, form({ workDone: "  " }))).toBe("Write what was done.");
		expect(finishProblem(job, form({ hours: "" }))).toContain("hours on site");
		expect(finishProblem(job, form({ signedBy: " " }))).toBe("Write the customer's name.");
		expect(finishProblem(job, form({ signature: "" }))).toBe("The customer must sign.");
	});

	it("does not ask the customer to sign again when the job was sent back with their signature", () => {
		expect(finishProblem({ ...job, signed: true }, form({ signature: "" }))).toBe("");
		expect(finishProblem({ ...job, signed: true }, form({ signature: "", signedBy: " " }))).toBe("Write the customer's name.");
	});

	it("does not ask for hours when the company does not", () => {
		expect(finishProblem({ ...job, show_hours: false }, form({ hours: "" }))).toBe("");
	});

	it("asks a customer who was not there for a reason, and for no name or signature", () => {
		const absent = form({ customerNotPresent: true, signedBy: "", signature: "" });

		expect(finishProblem(job, absent)).toBe("Say why the customer was not there.");
		expect(finishProblem(job, { ...absent, notPresentReason: "Left the key with a neighbour" })).toBe("");
	});
});

describe("finishArguments", () => {
	it("is the form as the call takes it, with the ticked parts", () => {
		expect(finishArguments(job, form({ otherPartsUsed: "Two screws" }), new Set(["row-1"]))).toEqual({
			task: "TASK-1",
			completion_status: "Fully Completed",
			work_done: "Replaced the belt",
			hours: 1.5,
			parts_installed: ["row-1"],
			other_parts_used: "Two screws",
			customer_not_present: 0,
			signed_by: "Jane Alvarez",
			signature: SIGNATURE,
		});
	});

	it("sends no signature when the job keeps the one it has", () => {
		expect(finishArguments({ ...job, signed: true }, form({ signature: "" }), new Set()).signature).toBeUndefined();
	});

	it("sends no hours when the company does not ask for them", () => {
		expect(finishArguments({ ...job, show_hours: false }, form(), new Set()).hours).toBeUndefined();
	});

	it("sends the reason, and no name or signature, for a customer who was not there", () => {
		const args = finishArguments(job, form({ customerNotPresent: true, notPresentReason: "Away", signedBy: "x", signature: SIGNATURE }), new Set());

		expect(args.customer_not_present).toBe(1);
		expect(args.not_present_reason).toBe("Away");
		expect(args.signed_by).toBeUndefined();
		expect(args.signature).toBeUndefined();
	});
});
