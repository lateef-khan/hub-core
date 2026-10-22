import { describe, expect, it } from "vitest";
import { coverageChip, nowRows, stepLabel, workChips } from "./chips.js";

const t = (text, values = []) => text.replace(/\{(\d+)\}/g, (_match, index) => values[index]);
// Desk writes a user's date as MM-DD-YYYY by default.
const formatDate = (iso) => iso.split("-").slice(1).concat(iso.split("-")[0]).join("-");

const COVERED = { parts_covered: 1, labor_covered: 1, parts_covered_until: "2028-07-22", labor_covered_until: "2027-07-23" };

describe("coverageChip", () => {
	it("is green, with both dates, for a unit whose parts and labor are covered", () => {
		expect(coverageChip(COVERED, t, formatDate)).toEqual({
			theme: "green",
			text: "Covered",
			title: "Parts until 07-22-2028 · Labor until 07-23-2027",
		});
	});

	it("is blue for a unit with only one of them covered, and says which ended", () => {
		const chip = coverageChip({ ...COVERED, labor_covered: 0 }, t, formatDate);
		expect(chip.theme).toBe("blue");
		expect(chip.text).toBe("Partly covered");
		expect(chip.title).toBe("Parts until 07-22-2028 · Labor ended 07-23-2027");
	});

	it("is orange for a unit whose coverage has ended", () => {
		const chip = coverageChip({ parts_covered: 0, labor_covered: 0, parts_covered_until: "2026-01-01", labor_covered_until: null }, t, formatDate);
		expect(chip).toEqual({
			theme: "amber",
			text: "Out of warranty",
			title: "Parts ended 01-01-2026 · Labor not covered",
		});
	});

	it("is gray for a unit that was never covered", () => {
		const chip = coverageChip({ parts_covered: 0, labor_covered: 0, parts_covered_until: null, labor_covered_until: null }, t, formatDate);
		expect(chip.theme).toBe("gray");
		expect(chip.text).toBe("Not covered");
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
