import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The Customer list as Frappe builds it when it runs the list script's onload: the standard filter row with ERPNext's own
// boxes, and the list's own filters (here one: Customer Group is Retail).
function loadList({ answers = {}, desk_origin, framed = false } = {}) {
	const erpnext_onload = vi.fn();
	const xcall = vi.fn((method, args) => Promise.resolve(typeof answers === "function" ? answers(args) : answers[args.query] || []));
	// The page's window: framed, its `top` is another window and `parent` is Chatwoot's; not framed, its `top` is itself.
	const parent = { postMessage: vi.fn() };
	const window = { open: vi.fn(), parent, top: parent };
	window.self = framed ? window : window.top = window;
	const listeners = [];
	window.addEventListener = vi.fn((type, listener) => type === "message" && listeners.push(listener));
	window.removeEventListener = vi.fn((type, listener) => listeners.splice(listeners.indexOf(listener), 1));
	const loaded = runDeskScript(["phone_search_digits.js", "customer_list.js"], {
		globals: { window },
		frappe: {
			boot: { hub_desk_origin: desk_origin },
			listview_settings: { Customer: { onload: erpnext_onload } },
			utils: { debounce: (fn) => fn },
			xcall,
		},
	});
	const box = {
		wrapper: { name: "search box" },
		value: "",
		get_value: () => box.value,
		set_input: (value) => (box.value = value),
		// Frappe's set_value runs the field's onchange.
		set_value: (value) => ((box.value = value), box.df.onchange()),
	};
	const row = { prepend: vi.fn() };
	const filter_area = { standard_filters_wrapper: row, debounced_refresh_list_view: vi.fn(), clear: vi.fn() };
	const page = { add_field: vi.fn((df) => Object.assign(box, { df })), fields_dict: {} };
	const listview = { page, filter_area, get_filters_for_args: () => [["Customer", "customer_group", "=", "Retail"]] };
	const original_clear = filter_area.clear;
	const open_list = () => loaded.frappe.listview_settings.Customer.onload(listview);
	open_list();
	// A message as the browser delivers it: from `source` at `origin`, with `data` as Chatwoot sends it (a JSON string).
	const receive = async (data, { source = parent, origin = desk_origin } = {}) => {
		for (const listener of [...listeners]) listener({ source, origin, data: typeof data === "string" ? data : JSON.stringify(data) });
		await settle();
	};
	const type = async (text) => {
		box.value = text;
		box.df.onchange();
		await settle();
	};
	return { ...loaded, box, row, page, listview, filter_area, original_clear, xcall, erpnext_onload, type, window, parent, listeners, open_list, receive };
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
		expect(xcall).toHaveBeenCalledWith("hub_erp.service.customer_360.find", { query: "Jane" });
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

const DESK = "https://desk.example.com";
const FETCH_INFO = "chatwoot-dashboard-app:fetch-info";
const app_context = (data) => ({ event: "appContext", data });
const conversation_of = (phone_number) => ({ meta: { sender: { phone_number } } });
const PHONE_MATCH = { 5125550142: [{ customer: "Jane Alvarez" }] };

describe("the Customer list inside Chatwoot's Dashboard App tab", () => {
	const framed = () => loadList({ framed: true, desk_origin: DESK, answers: PHONE_MATCH });

	it("searches the number of the conversation's contact, as its last ten digits", async () => {
		const { receive, box, xcall, listview } = framed();
		await receive(app_context({ conversation: conversation_of("+15125550142"), contact: {} }));
		expect(box.value).toBe("5125550142");
		expect(xcall).toHaveBeenCalledWith("hub_erp.service.customer_360.find", { query: "5125550142" });
		expect(listview.get_filters_for_args()).toContainEqual(["Customer", "name", "in", ["Jane Alvarez"]]);
	});

	it("takes the number of the contact when the conversation's sender has none", async () => {
		const { receive, box } = framed();
		await receive(app_context({ conversation: conversation_of(null), contact: { phone_number: "+15125550142" } }));
		expect(box.value).toBe("5125550142");
	});

	it("asks Chatwoot for the contact once the list is ready, and only Chatwoot's origin", () => {
		const { parent } = framed();
		expect(parent.postMessage).toHaveBeenCalledTimes(1);
		expect(parent.postMessage).toHaveBeenCalledWith(FETCH_INFO, DESK);
	});

	it.each([
		["a window that is not the frame's parent", { source: {} }],
		["another origin", { origin: "https://evil.example.com" }],
	])("ignores a message from %s", async (_name, from) => {
		const { receive, box, xcall } = framed();
		await receive(app_context({ conversation: conversation_of("+15125550142") }), from);
		expect(box.value).toBe("");
		expect(xcall).not.toHaveBeenCalled();
	});

	it.each([
		["text that is not JSON", "hello"],
		["JSON that is no object", "null"],
		["another event", { event: "somethingElse", data: { conversation: conversation_of("+15125550142") } }],
		["a context with no data", { event: "appContext" }],
		["a context with no number", app_context({ conversation: conversation_of(null), contact: {} })],
		["a number of fewer than four digits", app_context({ conversation: conversation_of("+123") })],
	])("leaves the list as it is for %s", async (_name, message) => {
		const { receive, box, xcall, listview } = framed();
		await receive(message);
		expect(box.value).toBe("");
		expect(xcall).not.toHaveBeenCalled();
		expect(listview.get_filters_for_args()).toEqual([["Customer", "customer_group", "=", "Retail"]]);
	});

	it("listens for the list that is open now, not for the one before it", async () => {
		const { open_list, listeners } = framed();
		open_list();
		expect(listeners).toHaveLength(1);
	});

	it.each([
		["the list is not framed", { framed: false, desk_origin: DESK }],
		["the site has no Desk address", { framed: true, desk_origin: undefined }],
	])("does not listen when %s", ({}, options) => {
		const { listeners, parent } = loadList(options);
		expect(listeners).toHaveLength(0);
		expect(parent.postMessage).not.toHaveBeenCalled();
	});
});
