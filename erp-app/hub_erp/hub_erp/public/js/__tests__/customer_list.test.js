import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The Customer list as Frappe builds it when it runs the list script's onload: the standard filter row with ERPNext's own
// boxes, and the list's own filters (here one: Customer Group is Retail).
function loadList({ answers = {} } = {}) {
	const erpnext_onload = vi.fn();
	const xcall = vi.fn((method, args) => Promise.resolve(typeof answers === "function" ? answers(args) : answers[args.query] || []));
	const loaded = runDeskScript("customer_list.js", {
		frappe: {
			listview_settings: { Customer: { onload: erpnext_onload } },
			utils: { debounce: (fn) => fn },
			xcall,
		},
	});
	const box = { wrapper: { name: "search box" }, value: "", get_value: () => box.value, set_input: (value) => (box.value = value) };
	const row = { prepend: vi.fn() };
	const filter_area = { standard_filters_wrapper: row, debounced_refresh_list_view: vi.fn(), clear: vi.fn() };
	const page = { add_field: vi.fn((df) => Object.assign(box, { df })), fields_dict: {} };
	const listview = { page, filter_area, get_filters_for_args: () => [["Customer", "customer_group", "=", "Retail"]] };
	const original_clear = filter_area.clear;
	loaded.frappe.listview_settings.Customer.onload(listview);
	const type = async (text) => {
		box.value = text;
		box.df.onchange();
		await settle();
	};
	return { ...loaded, box, row, page, listview, filter_area, original_clear, xcall, erpnext_onload, type };
}

const settle = () => new Promise((resolve) => setTimeout(resolve));
const MATCH = { Jane: [{ customer: "Jane Alvarez" }, { customer: "Jane Alvarez" }, { customer: "Peak Fitness Gym" }] };

describe("the search box of the Customer list", () => {
	it("keeps ERPNext's own list setup", () => {
		const { erpnext_onload, listview } = loadList();
		expect(erpnext_onload).toHaveBeenCalledWith(listview);
	});

	it("is the first box of the standard filter row, as a plain search box", () => {
		const { box, row, page } = loadList();
		expect(page.add_field).toHaveBeenCalledWith(expect.objectContaining({ fieldtype: "Data" }), row);
		expect(row.prepend).toHaveBeenCalledWith(box.wrapper);
	});

	it("narrows the list to the customers that the Customer 360 search finds, each once, next to the list's other filters", async () => {
		const { type, xcall, listview, filter_area } = loadList({ answers: MATCH });
		await type("Jane");
		expect(xcall).toHaveBeenCalledWith("hub_erp.service.customer_360.find", { query: "Jane", limit: 200 });
		expect(listview.get_filters_for_args()).toEqual([
			["Customer", "customer_group", "=", "Retail"],
			["Customer", "name", "in", ["Jane Alvarez", "Peak Fitness Gym"]],
		]);
		expect(filter_area.debounced_refresh_list_view).toHaveBeenCalled();
	});

	it("shows no customer when nothing matches", async () => {
		const { type, listview } = loadList();
		await type("zzzz");
		expect(listview.get_filters_for_args()).toContainEqual(["Customer", "name", "in", [""]]);
	});

	it("shows the normal list again when the box is cleared", async () => {
		const { type, listview, filter_area } = loadList({ answers: MATCH });
		await type("Jane");
		filter_area.debounced_refresh_list_view.mockClear();
		await type("");
		expect(listview.get_filters_for_args()).toEqual([["Customer", "customer_group", "=", "Retail"]]);
		expect(filter_area.debounced_refresh_list_view).toHaveBeenCalled();
	});

	it("does not ask the server for one letter, and keeps the normal list", async () => {
		const { type, xcall, listview } = loadList();
		await type("J");
		expect(xcall).not.toHaveBeenCalled();
		expect(listview.get_filters_for_args()).toEqual([["Customer", "customer_group", "=", "Retail"]]);
	});

	it("drops the answer of a search the person has typed past", async () => {
		let release;
		const slow = new Promise((resolve) => (release = resolve));
		const { type, listview, box, xcall } = loadList();
		xcall.mockImplementationOnce(() => slow);
		xcall.mockImplementationOnce(() => Promise.resolve([{ customer: "Marcus Lee" }]));
		await type("Jane");
		await type("Marcus");
		release([{ customer: "Jane Alvarez" }]);
		await settle();
		expect(box.value).toBe("Marcus");
		expect(listview.get_filters_for_args()).toContainEqual(["Customer", "name", "in", ["Marcus Lee"]]);
	});

	it("is emptied by Clear all filters, which then shows the normal list", async () => {
		const { type, box, listview, filter_area, original_clear } = loadList({ answers: MATCH });
		await type("Jane");
		filter_area.clear();
		expect(original_clear).toHaveBeenCalled();
		expect(box.value).toBe("");
		expect(listview.get_filters_for_args()).toEqual([["Customer", "customer_group", "=", "Retail"]]);
	});
});
