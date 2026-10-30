import { describe, expect, it } from "vitest";
import { runDeskScript } from "./desk_script.js";

const UNITS = [
	{ parts_covered: 1, labor_covered: 1, parts_covered_until: "2028-07-22", labor_covered_until: "2027-07-23" },
	{ parts_covered: 0, labor_covered: 0, parts_covered_until: "2026-01-01", labor_covered_until: null },
];

const load = () => runDeskScript("coverage_pill.js").hub_erp.service;

describe("coverage_pill", () => {
	const unit = UNITS;
	it("is green with the end date while the coverage runs", () => {
		expect(load().coverage_pill(unit[0], "parts", "Parts")).toBe(
			'<span class="indicator-pill green">Parts until 07-22-2028</span>'
		);
	});

	it("is orange with the end date once it ended", () => {
		expect(load().coverage_pill(unit[1], "parts", "Parts")).toBe(
			'<span class="indicator-pill orange">Parts ended 01-01-2026</span>'
		);
	});

	it("is gray when the unit was never covered", () => {
		expect(load().coverage_pill(unit[1], "labor", "Labor")).toBe(
			'<span class="indicator-pill gray">Labor not covered</span>'
		);
	});
});
