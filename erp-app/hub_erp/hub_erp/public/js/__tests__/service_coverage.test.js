import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The framework's __ puts the values in the text's {0}, {1}...
const translate = (text, values = []) => text.replace(/\{(\d+)\}/g, (_, index) => values[index]);
const load = (overrides = {}) => runDeskScript("service_coverage.js", { ...overrides, globals: { __: translate } }).hub_erp.service;

// The rows of the design: a covered component, one covered for life, and one that has ended.
const ROWS = [
	{ component: "Parts", covered_until: "2036-10-17", covered: 1, lifetime: 0 },
	{ component: "Motor", covered_until: null, covered: 1, lifetime: 1 },
	{ component: "Cosmetic / wear", covered_until: "2027-04-20", covered: 0, lifetime: 0 },
];
// The place `mount_coverage_list` fills with the framework UI kit list (frontend/src/pages/coverage_list/).
const LIST = '<div class="hub-coverage-list"></div>';
const BUNDLE = ["/assets/hub_erp/frontend/coverage_list/coverage_list.css", "/assets/hub_erp/frontend/coverage_list/coverage_list.js"];

describe("the coverage status line", () => {
	const status = (view) => load().coverage_status_html(view);

	it("says Covered with a green dot when every component is covered", () => {
		expect(status({ status: "covered", covered: 8, total: 8 })).toBe(
			'<div class="hub-coverage-status"><span class="indicator green">Covered</span></div>'
		);
	});

	it("says how many parts are covered, with an orange dot, when some are", () => {
		expect(status({ status: "partly", covered: 6, total: 8 })).toBe(
			'<div class="hub-coverage-status"><span class="indicator orange">Partly covered: 6 of 8 components</span></div>'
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

	it("puts the place of the list under the status line", () => {
		expect(load().coverage_view_html(VIEW)).toBe(
			'<div class="hub-coverage"><div class="hub-coverage-status"><span class="indicator orange">Partly covered: 2 of 3 components</span></div>' +
				`${LIST}</div>`
		);
	});

	it("keeps the list under See components when collapsed", () => {
		expect(load().coverage_view_html(VIEW, { collapsed: true })).toBe(
			'<div class="hub-coverage"><div class="hub-coverage-status"><span class="indicator orange">Partly covered: 2 of 3 components</span></div>' +
				`<details class="hub-coverage-parts"><summary>See components</summary>${LIST}</details></div>`
		);
	});

	it("is the status line alone for a unit with no coverage", () => {
		expect(load().coverage_view_html({ status: "none", covered: 0, total: 0, rows: [] }, { collapsed: true })).toBe(
			'<div class="hub-coverage"><div class="hub-coverage-status"><span class="indicator red">Not covered</span></div></div>'
		);
	});

});

describe("the coverage list", () => {
	// A fake of the place the view left: `host` is the list's element, in the page unless a newer view replaced it.
	function place(connected = true) {
		const host = { isConnected: connected };
		return { host, container: { querySelector: vi.fn((selector) => (selector === ".hub-coverage-list" ? host : null)) } };
	}
	function loadList() {
		const lists = [];
		const mount = vi.fn(() => {
			const list = { destroy: vi.fn() };
			lists.push(list);
			return list;
		});
		const require = vi.fn(() => Promise.resolve());
		const { hub_erp } = runDeskScript("service_coverage.js", { frappe: { require } });
		hub_erp.coverage_list = { mount };
		return { service: hub_erp.service, mount, require, lists };
	}
	const VIEW = { status: "covered", covered: 1, total: 1, rows: ROWS };

	it("loads the list's app and draws the view's rows in its place, with the user's dates", async () => {
		const { service, mount, require } = loadList();
		const { host, container } = place();
		await service.mount_coverage_list({}, container, VIEW);

		expect(require).toHaveBeenCalledWith(BUNDLE);
		expect(mount).toHaveBeenCalledWith(host, ROWS, { formatDate: expect.any(Function), formatNumber: expect.any(Function) });
		expect(mount.mock.calls[0][2].formatDate("2036-10-17")).toBe("10-17-2036");
	});

	it("takes down the list it drew before, and draws none when a newer view replaced the place", async () => {
		const { service, mount, lists } = loadList();
		const owner = {};
		await service.mount_coverage_list(owner, place().container, VIEW);
		await service.mount_coverage_list(owner, place(false).container, VIEW);

		expect(lists[0].destroy).toHaveBeenCalled();
		expect(mount).toHaveBeenCalledTimes(1);
		expect(owner.hub_coverage_list).toBeNull();
	});

	it("draws only the latest of two views whose app loads overlap, in that view's own place", async () => {
		const { service, mount, require } = loadList();
		const loads = [];
		require.mockImplementation(() => new Promise((resolve) => loads.push(resolve)));
		const owner = {};
		const first = place();
		const second = place();
		const drawn = [service.mount_coverage_list(owner, first.container, VIEW), service.mount_coverage_list(owner, second.container, VIEW)];
		loads.forEach((resolve) => resolve());
		await Promise.all(drawn);

		expect(mount).toHaveBeenCalledTimes(1);
		expect(mount).toHaveBeenCalledWith(second.host, ROWS, expect.anything());
		expect(owner.hub_coverage_list).toBe(mount.mock.results[0].value);
	});

	it("loads nothing for a view with no components", async () => {
		const { service, require } = loadList();
		await service.mount_coverage_list({}, { querySelector: () => null }, { status: "none", covered: 0, total: 0, rows: [] });

		expect(require).not.toHaveBeenCalled();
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

describe("the coverage of a form", () => {
	// A form with no tabs: the dashboard adds a section and hands back its body, and `first` moves it above the others.
	function formWith(doc) {
		const prependTo = vi.fn();
		const find = vi.fn(() => ({ remove: vi.fn() }));
		const frm = {
			doc,
			wrapper: { querySelector: () => ({ isConnected: true }) },
			layout: { tabs: [], wrapper: { find } },
			dashboard: { parent: "dashboard-parent", add_section: vi.fn(() => ({ closest: () => ({ prependTo }) })) },
		};
		return { frm, prependTo, find };
	}
	function loadForm(overrides = {}) {
		const { hub_erp } = runDeskScript(["form_section.js", "service_coverage.js"], { globals: { __: translate }, ...overrides });
		hub_erp.coverage_list = { mount: vi.fn(() => ({ destroy: vi.fn() })) };
		return hub_erp;
	}

	it("draws the view of the form's unit as a section of the form, above the others, and its list in it", async () => {
		const view = { status: "covered", covered: 1, total: 1, rows: [ROWS[0]] };
		const server = vi.fn().mockResolvedValue({ covered: 1, view });
		const hub_erp = loadForm({ server, frappe: { require: vi.fn(() => Promise.resolve()) } });
		const { frm, prependTo } = formWith({ serial_no: "T85-JA-0001" });
		await hub_erp.service.show_coverage(frm, "2026-10-29", { collapsed: true });

		expect(server).toHaveBeenCalledWith("hub_erp.service.claims.coverage_of", { serial_no: "T85-JA-0001", on_date: "2026-10-29" });
		expect(frm.dashboard.add_section).toHaveBeenCalledWith(
			hub_erp.service.coverage_view_html(view, { collapsed: true }),
			"",
			"hub-coverage-holder"
		);
		expect(prependTo).toHaveBeenCalledWith("dashboard-parent");
		await vi.waitFor(() => expect(hub_erp.coverage_list.mount).toHaveBeenCalledWith(expect.anything(), [ROWS[0]], expect.anything()));
	});

	it("takes the section and its list down when the form's unit is cleared", async () => {
		const hub_erp = loadForm();
		const list = { destroy: vi.fn() };
		const { frm, find } = formWith({ serial_no: "" });
		frm.hub_coverage_list = list;
		await hub_erp.service.show_coverage(frm);

		expect(find).toHaveBeenCalledWith(".hub-coverage-holder");
		expect(list.destroy).toHaveBeenCalled();
	});
});
