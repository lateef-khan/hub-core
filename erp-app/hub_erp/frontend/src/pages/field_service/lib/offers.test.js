import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { installTranslation, removeTranslation } from "../test-support.js";
import { acceptArguments, acceptQuestion, cannotAcceptText, declineArguments, declineReasons, payLine } from "./offers.js";

beforeEach(installTranslation);
afterEach(removeTranslation);

describe("the question before an Accept", () => {
	it("asks for the visit by the day the office wants it", () => {
		expect(acceptQuestion({ visit_by: "2026-11-10" })).toBe("Accept this job? Please visit by Nov 10, 2026.");
	});

	it("leaves the day out when the office gave none", () => {
		expect(acceptQuestion({ visit_by: null })).toBe("Accept this job?");
	});
});

describe("the pay estimate", () => {
	it("says the amount and how it adds up", () => {
		expect(payLine({ estimate: "$142.50", estimate_basis: "1.5 h × $95.00" })).toBe("Pay estimate: $142.50 (1.5 h × $95.00)");
	});

	it("says only the amount when there is no basis, and nothing when the pricing gives none", () => {
		expect(payLine({ estimate: "$150.00", estimate_basis: "" })).toBe("Pay estimate: $150.00");
		expect(payLine({ estimate: null, estimate_basis: "" })).toBe("");
	});
});

describe("the sentence of a refused Accept", () => {
	const NO_PRICE = "This job cannot be accepted online. Please call the office.";

	const refusedWith = (values) => ({ responseJSON: { _server_messages: JSON.stringify([JSON.stringify({ message: NO_PRICE })]), ...values } });

	it("is the server's sentence when the Accept was refused for no price", () => {
		expect(cannotAcceptText(refusedWith({ exc_type: "CannotAcceptOnline" }))).toBe(NO_PRICE);
	});

	it("is empty for any other refusal, so the general text shows", () => {
		expect(cannotAcceptText(refusedWith({ exc_type: "ValidationError" }))).toBe("");
		expect(cannotAcceptText(new Error("offline"))).toBe("");
	});
});

describe("what the answer sends", () => {
	it("is the offer and a yes for an Accept", () => {
		expect(acceptArguments({ name: "OFFER-1" })).toEqual({ offer: "OFFER-1", accepted: 1 });
	});

	it("is the offer, a no, the reason and the trimmed note for a Decline, and leaves out what was not given", () => {
		expect(declineArguments({ name: "OFFER-1" }, "Too far", "  An hour away ")).toEqual({ offer: "OFFER-1", accepted: 0, reason: "Too far", note: "An hour away" });
		expect(declineArguments({ name: "OFFER-1" }, "", "  ")).toEqual({ offer: "OFFER-1", accepted: 0, reason: undefined, note: undefined });
	});

	it("offers the five reasons of the design, in its order", () => {
		expect(declineReasons().map((reason) => reason.value)).toEqual(["Too far", "Too busy", "No skill", "Price", "Other"]);
	});
});
