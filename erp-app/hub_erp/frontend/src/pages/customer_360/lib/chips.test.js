import { describe, expect, it } from "vitest";
import { coverageChip, nowRows, stepLabel, workChips } from "./chips.js";

const t = (text, values = []) => text.replace(/\{(\d+)\}/g, (_match, index) => values[index]);
// Desk writes a user's date as MM-DD-YYYY by default.
const formatDate = (iso) => iso.split("-").slice(1).concat(iso.split("-")[0]).join("-");

const FRAME = { component: "Frame", covered: 1, covered_until: "2028-07-22", lifetime: 0 };
const BATTERY = { component: "Battery", covered: 1, covered_until: "2027-07-23", lifetime: 0 };
const ENDED_SCREEN = { component: "Screen", covered: 0, covered_until: "2026-01-01", lifetime: 0 };

describe("coverageChip", () => {
	it("is green, with every date, for a unit whose components are all covered", () => {
		expect(coverageChip({ components: [FRAME, BATTERY] }, t, formatDate)).toEqual({
			theme: "green",
			text: "Covered",
			title: "Frame until 07-22-2028 · Battery until 07-23-2027",
		});
	});

	it("says lifetime for a component covered for life", () => {
		const chip = coverageChip({ components: [{ component: "Motor", covered: 1, covered_until: null, lifetime: 1 }] }, t, formatDate);
		expect(chip).toEqual({ theme: "green", text: "Covered", title: "Motor: lifetime" });
	});

	it("is blue for a unit with only some components covered, and says which ended", () => {
		const chip = coverageChip({ components: [FRAME, ENDED_SCREEN] }, t, formatDate);
		expect(chip.theme).toBe("blue");
		expect(chip.text).toBe("Partly covered");
		expect(chip.title).toBe("Frame until 07-22-2028 · Screen ended 01-01-2026");
	});

	it("is orange for a unit whose coverage has ended", () => {
		const chip = coverageChip({ components: [ENDED_SCREEN, { component: "Frame", covered: 0, covered_until: null, lifetime: 0 }] }, t, formatDate);
		expect(chip).toEqual({
			theme: "amber",
			text: "Out of warranty",
			title: "Screen ended 01-01-2026 · Frame not covered",
		});
	});

	it("is gray for a unit that was never covered", () => {
		for (const unit of [{ components: [] }, {}]) {
			const chip = coverageChip(unit, t, formatDate);
			expect(chip.theme).toBe("gray");
			expect(chip.text).toBe("Not covered");
		}
	});
});

describe("workChips", () => {
	it("has a chip, linked to its document, for each piece of open work on the unit", () => {
		const chips = workChips({ case: { name: "ISS-1" }, claim: { name: "WC-1" }, rma: { name: "RMA-1" } }, t);
		expect(chips.map(({ text, doctype, name }) => [text, doctype, name])).toEqual([
			["Case ISS-1", "Issue", "ISS-1"],
			["Claim WC-1", "Warranty Claim", "WC-1"],
			["RMA RMA-1", "RMA", "RMA-1"],
		]);
	});

	it("has none for a unit with no open work", () => {
		expect(workChips({ case: null, claim: null, rma: null }, t)).toEqual([]);
	});
});

describe("stepLabel", () => {
	it("names the two steps and gives no label to a unit with none", () => {
		expect(stepLabel({ action: "make_claim", issue: "ISS-1" }, t)).toBe("Make claim");
		expect(stepLabel({ action: "start_rma" }, t)).toBe("Start RMA");
		expect(stepLabel(null, t)).toBe("");
	});
});

describe("nowRows", () => {
	it("lists the four counts of the Right now card in order", () => {
		const rows = nowRows({ cases: 1, visits: 0, draft_rmas: 1, orders: 3 }, t);
		expect(rows.map((row) => [row.label, row.count])).toEqual([
			["Open cases", 1],
			["Visits booked", 0],
			["Draft RMAs", 1],
			["Open orders", 3],
		]);
	});
});
