import { describe, expect, it } from "vitest";
import { runDeskScript } from "./desk_script.js";

const load = () => runDeskScript("coverage_pill.js").hub_erp.service;

describe("coverage_pill", () => {
	it("is green with the end date while the component is covered", () => {
		const row = { component: "Frame", covered: 1, covered_until: "2028-07-22", lifetime: 0 };
		expect(load().coverage_pill(row)).toBe('<span class="indicator-pill green">Frame until 07-22-2028</span>');
	});

	it("is green and says lifetime for a component covered for life", () => {
		const row = { component: "Motor", covered: 1, covered_until: null, lifetime: 1 };
		expect(load().coverage_pill(row)).toBe('<span class="indicator-pill green">Motor: lifetime</span>');
	});

	it("is orange with the end date once it ended", () => {
		const row = { component: "Battery", covered: 0, covered_until: "2026-01-01", lifetime: 0 };
		expect(load().coverage_pill(row)).toBe('<span class="indicator-pill orange">Battery ended 01-01-2026</span>');
	});

	it("is gray when the component was never covered", () => {
		const row = { component: "Screen", covered: 0, covered_until: null, lifetime: 0 };
		expect(load().coverage_pill(row)).toBe('<span class="indicator-pill gray">Screen not covered</span>');
	});

	it("writes a component name that holds markup as text", () => {
		const row = { component: "<b>Deck</b>", covered: 0, covered_until: null, lifetime: 0 };
		expect(load().coverage_pill(row)).not.toContain("<b>");
	});
});
