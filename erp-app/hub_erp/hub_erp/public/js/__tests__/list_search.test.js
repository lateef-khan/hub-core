// @vitest-environment jsdom
import jQuery from "jquery";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

const $ = jQuery;
const FIND = "hub_erp.search.list_search.find";
const BOOT = { lists: ["Customer", "Sales Order"], list_min_chars: 3 };

const COUNT = "/api/method/frappe.desk.reportview.get_count";

function countOf(records, requests) {
	return vi.fn((doctype, { filters, limit }, cache) => {
		requests.push(
			cache
				? { type: "GET", url: `${COUNT}?${new URLSearchParams({ doctype, filters: JSON.stringify(filters), limit })}` }
				: { type: "POST", url: COUNT, body: { doctype, filters, limit } }
		);
		const kept = records.filter((record) =>
			filters.every(([, field, operator, value]) => (operator === "in" ? value.includes(record[field]) : record[field] === value))
		);
		return Promise.resolve(limit ? Math.min(kept.length, limit) : kept.length);
	});
}

class ListView {
	constructor(doctype, filters = [], db = null) {
		this.doctype = doctype;
		this.filters = filters;
		this.db = db;
		this.count_upper_bound = 1001;
		this.page = { page_form: $('<div class="page-form">').appendTo(document.body) };
		this.$frappe_list = $('<div class="frappe-list">').appendTo(document.body);
		this.$result = $('<div class="result">').appendTo(this.$frappe_list);
		this.data = [];
	}

	render_list() {
		this.$result.find(".list-row-container").remove();
		for (const doc of this.data) {
			this.$result.append(
				`<div class="list-row-container"><div class="list-row"><input class="list-row-checkbox" data-name="${doc.name}"><a>${doc.name}</a></div></div>`
			);
		}
	}

	setup_filter_area() {
		const row = $('<div class="standard-filter-section"><div class="id-box"></div></div>').appendTo(this.page.page_form);
		const area = {
			standard_filters_wrapper: row,
			$mobile_id_filter: $('<div class="mobile-id-filter">').appendTo(this.page.page_form),
			button_filters: [],
			row_filters: [],
			get() {
				return [...this.button_filters, ...this.get_standard_filters()];
			},
			get_standard_filters() {
				return this.row_filters;
			},
			set_standard_filter(filters) {
				const in_row = filters.filter((filter) => filter[1] === "customer" && filter[2] === "=");
				this.row_filters.push(...in_row);
				return { non_standard_filters: filters.filter((filter) => !in_row.includes(filter)), promise: Promise.resolve() };
			},
			set(filters) {
				const { non_standard_filters, promise } = this.set_standard_filter(filters);
				this.button_filters.push(...non_standard_filters);
				return promise;
			},
			place_id_filter: vi.fn(),
			refresh_list_view: vi.fn(),
			clear: vi.fn(() => Promise.resolve()),
		};
		this.filter_area = area;
		if (this.filters.length) return area.set(this.filters);
	}

	get_filters_for_args() {
		return this.filter_area.get();
	}

	get_no_result_message() {
		return `No ${this.doctype} found`;
	}

	get_search_params() {
		return this.get_filters_for_args().map(([, field, operator, value]) => `${field} ${operator} ${value}`);
	}

	get_count_str() {
		return this.db
			.count(this.doctype, { filters: this.get_filters_for_args(), limit: this.count_upper_bound }, Boolean(this.count_upper_bound))
			.then((total) => `${this.data.length} of ${total}`);
	}
}

function openList(doctype, { answer = { names: [], why: {}, too_many: false }, filters = [], phone = false, records = [] } = {}) {
	const server = vi.fn(() => Promise.resolve(answer));
	const requests = [];
	const db = { count: countOf(records, requests) };
	const apps = [];
	const list_search_why = {
		mount: vi.fn((host, rows) => {
			const app = { rows, destroyed: false, destroy: () => (app.destroyed = true) };
			apps.push(app);
			return app;
		}),
	};
	const window = { matchMedia: () => ({ matches: phone }) };
	const ListViewOfTest = class extends ListView {};
	const loaded = runDeskScript(["search/search_box.js", "search/list_search.js"], {
		globals: { $, document, window, __: (text, args = []) => text.replace(/\{(\d+)\}/g, (_all, n) => args[n]) },
		frappe: {
			views: { ListView: ListViewOfTest },
			boot: { hub_erp_search: BOOT },
			ui: { empty_state: { html: ({ title, description }) => `${title}. ${description}` } },
			require: vi.fn(() => Promise.resolve()),
			db,
		},
		server,
	});
	loaded.hub_erp.list_search_why = list_search_why;
	const listview = new ListViewOfTest(doctype, filters, db);
	const setup = listview.setup_filter_area();
	const input = () => listview.page.page_form.find(".hub-list-search-box input");
	const search = async (text) => {
		input().val(text).trigger($.Event("keydown", { key: "Enter" }));
		await settle();
	};

	const refresh = async (names) => {
		listview.data = names.map((name) => ({ name }));
		listview.render_list();
		await settle();
	};

	return { listview, server, input, search, setup, refresh, apps, requests };
}

const settle = () => new Promise((resolve) => setTimeout(resolve));

describe("the one search box of a list", () => {
	beforeEach(() => {
		document.body.innerHTML = "";
	});

	it("stands in the filter row, whose own boxes the page hides, and has no placeholder or hint", () => {
		const { listview, input } = openList("Sales Order");
		const row = listview.filter_area.standard_filters_wrapper;
		expect(row.children().first().hasClass("hub-list-search-box")).toBe(true);
		expect(listview.page.page_form.hasClass("hub-list-search")).toBe(true);
		expect(input().attr("placeholder")).toBeUndefined();
	});

	it("stands above the list on a phone, where the framework puts the ID box", () => {
		const { listview } = openList("Sales Order", { phone: true });
		expect(listview.filter_area.$mobile_id_filter.find(".hub-list-search-box")).toHaveLength(1);
	});

	it("leaves a list that no boot fact names on its filter boxes", () => {
		const { listview } = openList("Supplier");
		expect(listview.page.page_form.hasClass("hub-list-search")).toBe(false);
		expect(listview.page.page_form.find(".hub-list-search-box")).toHaveLength(0);
	});

	it("sends a saved or linked filter to the Filters button, where it is counted, not to a hidden box of the row", async () => {
		const { listview, setup } = openList("Sales Order", { filters: [["Sales Order", "customer", "=", "Dana Whitfield"]] });
		await setup;
		expect(listview.filter_area.button_filters).toEqual([["Sales Order", "customer", "=", "Dana Whitfield"]]);
		expect(listview.get_filters_for_args()).toEqual([["Sales Order", "customer", "=", "Dana Whitfield"]]);
	});

	it("narrows the list to the documents the server finds, next to the Filters' filters", async () => {
		const answer = { names: ["SO-0001", "SO-0007"], why: {}, too_many: false };
		const { listview, server, search, setup } = openList("Sales Order", { answer, filters: [["Sales Order", "status", "=", "Draft"]] });
		await setup;
		await search("dana whit");
		expect(server).toHaveBeenCalledWith(FIND, { doctype: "Sales Order", text: "dana whit" });
		expect(listview.get_filters_for_args()).toEqual([
			["Sales Order", "status", "=", "Draft"],
			["Sales Order", "name", "in", ["SO-0001", "SO-0007"]],
		]);
		expect(listview.filter_area.refresh_list_view).toHaveBeenCalled();
	});

	it.each([200, 500])(
		"counts %i found names in the request's body, not its address, next to the Filters' filters",
		async (found) => {
			const names = Array.from({ length: found }, (_value, n) => `CUST-${String(n + 1).padStart(5, "0")}`);
			const records = [
				...names.map((name, n) => ({ name, status: n % 2 ? "Inactive" : "Active" })),
				{ name: "CUST-99999", status: "Active" },
			];
			const answer = { names, why: {}, too_many: true };
			const { listview, search, setup, requests } = openList("Customer", {
				answer,
				records,
				filters: [["Customer", "status", "=", "Active"]],
			});
			await setup;
			await search("john");
			listview.data = names.slice(0, 20).map((name) => ({ name }));

			expect(await listview.get_count_str()).toBe(`20 of ${found / 2}`);
			expect(requests).toEqual([
				{
					type: "POST",
					url: COUNT,
					body: {
						doctype: "Customer",
						filters: [
							["Customer", "status", "=", "Active"],
							["Customer", "name", "in", names],
						],
						limit: 0,
					},
				},
			]);
			expect(listview.count_upper_bound).toBe(1001);
		}
	);

	it("counts the list as the framework does when nothing is searched", async () => {
		const records = [
			{ name: "CUST-00001", status: "Active" },
			{ name: "CUST-00002", status: "Inactive" },
		];
		const { listview, setup, requests } = openList("Customer", { records, filters: [["Customer", "status", "=", "Active"]] });
		await setup;
		expect(await listview.get_count_str()).toBe("0 of 1");
		expect(requests.map(({ type }) => type)).toEqual(["GET"]);
		expect(new URL(requests[0].url, "http://site").searchParams.get("limit")).toBe("1001");
	});

	it("keeps the documents it found out of the page's address, so a reload does not make them a filter", async () => {
		const answer = { names: ["SO-0001"], why: {}, too_many: false };
		const { listview, search, setup } = openList("Sales Order", { answer, filters: [["Sales Order", "status", "=", "Draft"]] });
		await setup;
		await search("dana");
		expect(listview.get_search_params()).toEqual(["status = Draft"]);
		expect(listview.get_filters_for_args()).toContainEqual(["Sales Order", "name", "in", ["SO-0001"]]);
	});

	it("shows no document, and says what to try, when the search finds none", async () => {
		const { listview, search } = openList("Sales Order");
		await search("zzqx");
		expect(listview.get_filters_for_args()).toEqual([["Sales Order", "name", "in", [""]]]);
		expect(listview.get_no_result_message()).toBe(
			"Nothing found for zzqx. A word is found from its start. A new record's words can take up to 15 minutes."
		);
	});

	it("asks nothing for fewer than three characters, and shows the whole list", async () => {
		const { listview, server, search } = openList("Sales Order");
		await search("jo");
		expect(server).not.toHaveBeenCalled();
		expect(listview.get_filters_for_args()).toEqual([]);
		expect(listview.get_no_result_message()).toBe("No Sales Order found");
	});

	it("says to add a word when the search stopped at its cap", async () => {
		const answer = { names: ["SO-0001"], why: {}, too_many: true };
		const { listview, search } = openList("Sales Order", { answer });
		await search("customer");
		const note = listview.$frappe_list.find(".hub-list-search-note");
		expect(note.css("display")).not.toBe("none");
		expect(note.text()).toBe("Too many matches. Add a word or a number.");
	});

	it("draws what found each row with one app for the rows on screen, and takes it down when the rows are drawn again", async () => {
		const dana = [{ value: "Dana Whitfield" }, { doctype: "Sales Order", name: "SO-0001" }];
		const answer = { names: ["Dana Whitfield", "Pat Kim"], why: { "Dana Whitfield": dana }, too_many: false };
		const { search, refresh, apps } = openList("Customer", { answer });
		await search("dana");
		await refresh(["Dana Whitfield", "Pat Kim"]);
		expect(apps).toHaveLength(1);
		expect(apps[0].rows.map((row) => [$(row.target).closest(".list-row-container").find("a").text(), row.reasons])).toEqual([
			["Dana Whitfield", dana],
		]);

		await refresh(["Dana Whitfield", "Pat Kim"]);
		expect(apps.map((app) => app.destroyed)).toEqual([true, false]);
		expect(apps[1].rows[0].target.isConnected).toBe(true);
	});

	it("takes the app down when the search is emptied and the whole list is drawn", async () => {
		const answer = { names: ["Dana Whitfield"], why: { "Dana Whitfield": [{ value: "Dana Whitfield" }] }, too_many: false };
		const { listview, search, refresh, apps } = openList("Customer", { answer });
		await search("dana");
		await refresh(["Dana Whitfield"]);
		listview.filter_area.clear(false);
		await refresh(["Dana Whitfield", "Pat Kim"]);
		expect(apps.map((app) => app.destroyed)).toEqual([true]);
	});

	it("is emptied with the filters when the list opens from a link with its own", async () => {
		const answer = { names: ["SO-0001"], why: {}, too_many: true };
		const { listview, search, input } = openList("Sales Order", { answer });
		await search("dana");
		listview.filter_area.clear(false);
		expect(input().val()).toBe("");
		expect(listview.get_filters_for_args()).toEqual([]);
		expect(listview.$frappe_list.find(".hub-list-search-note").css("display")).toBe("none");
	});

	it("searches what a list script puts in it", async () => {
		const { listview, server, input } = openList("Customer");
		listview.hub_list_search.set_text("+15125550142");
		await settle();
		expect(input().val()).toBe("+15125550142");
		expect(server).toHaveBeenCalledWith(FIND, { doctype: "Customer", text: "+15125550142" });
	});
});
