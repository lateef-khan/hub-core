import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// Frappe's __ puts the values in the text's {0}, {1}...
const translate = (text, values = []) => text.replace(/\{(\d+)\}/g, (_, index) => values[index]);
const load = (overrides = {}) => runDeskScript("service_coverage.js", { ...overrides, globals: { __: translate } }).hub_erp.service;

// The rows of the design: a covered component, one covered for life, and one that has ended.
const ROWS = [
	{ component: "Parts", covered_until: "2036-10-17", covered: 1, lifetime: 0 },
	{ component: "Motor", covered_until: null, covered: 1, lifetime: 1 },
	{ component: "Cosmetic / wear", covered_until: "2027-04-20", covered: 0, lifetime: 0 },
];
const TABLE =
	'<table class="table table-sm table-bordered hub-coverage-table">' +
	"<thead><tr><th>Component</th><th>Covered until</th><th>Status</th></tr></thead><tbody>" +
	"<tr><td>Parts</td><td>10-17-2036</td><td>Covered</td></tr>" +
	"<tr><td>Motor</td><td>Lifetime</td><td>Covered</td></tr>" +
	'<tr class="text-muted"><td>Cosmetic / wear</td><td>04-20-2027</td><td>Ended</td></tr>' +
	"</tbody></table>";

describe("the coverage status line", () => {
	const status = (view) => load().coverage_status_html(view);

	it("says Covered with a green dot when every component is covered", () => {
		expect(status({ status: "covered", covered: 8, total: 8 })).toBe(
			'<div class="hub-coverage-status"><span class="indicator green">Covered</span></div>'
		);
	});

	it("says how many parts are covered, with an orange dot, when some are", () => {
		expect(status({ status: "partly", covered: 6, total: 8 })).toBe(
			'<div class="hub-coverage-status"><span class="indicator orange">Partly covered: 6 of 8 parts</span></div>'
		);
	});

	it("says Not covered with a red dot when none is", () => {
		expect(status({ status: "none", covered: 0, total: 0 })).toBe(
			'<div class="hub-coverage-status"><span class="indicator red">Not covered</span></div>'
		);
	});
});

describe("the coverage view", () => {
	const VIEW = { status: "partly", covered: 2, total: 3, rows: ROWS };

	it("puts a row per component under the status line, Lifetime in the date column and an ended row grey", () => {
		expect(load().coverage_view_html(VIEW)).toBe(
			'<div class="hub-coverage"><div class="hub-coverage-status"><span class="indicator orange">Partly covered: 2 of 3 parts</span></div>' +
				`${TABLE}</div>`
		);
	});

	it("keeps the table under See parts when collapsed", () => {
		expect(load().coverage_view_html(VIEW, { collapsed: true })).toBe(
			'<div class="hub-coverage"><div class="hub-coverage-status"><span class="indicator orange">Partly covered: 2 of 3 parts</span></div>' +
				`<details class="hub-coverage-parts"><summary>See parts</summary>${TABLE}</details></div>`
		);
	});

	it("is the status line alone for a unit with no coverage", () => {
		expect(load().coverage_view_html({ status: "none", covered: 0, total: 0, rows: [] }, { collapsed: true })).toBe(
			'<div class="hub-coverage"><div class="hub-coverage-status"><span class="indicator red">Not covered</span></div></div>'
		);
	});

	it("shows a component name as text, not as markup", () => {
		const view = { status: "covered", covered: 1, total: 1, rows: [{ component: "<b>Deck</b>", covered_until: null, covered: 1, lifetime: 1 }] };
		expect(load().coverage_view_html(view)).toContain("<td>&lt;b&gt;Deck&lt;/b&gt;</td>");
	});
});

describe("the facts of a unit", () => {
	it("are label and value lines, and each warning is its own yellow alert", () => {
		expect(
			load().unit_facts_html({
				facts: [
					{ label: "Sold through", value: "Example Dealer" },
					{ label: "Shipped on", value: "10-16-2026" },
				],
				warnings: ["Bought on is before the ship day."],
			})
		).toBe(
			'<div class="hub-unit-facts">' +
				'<div class="hub-unit-fact"><span class="text-muted">Sold through</span> Example Dealer</div>' +
				'<div class="hub-unit-fact"><span class="text-muted">Shipped on</span> 10-16-2026</div>' +
				'<div class="alert alert-warning hub-unit-warning">Bought on is before the ship day.</div></div>'
		);
	});
});

describe("the coverage banner of a form", () => {
	it("draws the view of the form's unit on a plain background", async () => {
		const view = { status: "covered", covered: 1, total: 1, rows: [ROWS[0]] };
		const xcall = vi.fn().mockResolvedValue({ covered: 1, view });
		const service = load({ frappe: { xcall } });
		const frm = { doc: { serial_no: "T85-JA-0001" }, set_intro: vi.fn() };
		await service.show_coverage(frm, "2026-10-29", { collapsed: true });
		expect(xcall).toHaveBeenCalledWith("hub_erp.service.claims.coverage_of", { serial_no: "T85-JA-0001", on_date: "2026-10-29" });
		expect(frm.set_intro).toHaveBeenLastCalledWith(service.coverage_view_html(view, { collapsed: true }), "white");
	});
});
