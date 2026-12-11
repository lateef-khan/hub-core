import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The Customer list as the framework builds it when it runs the list script's onload, with the one search box of a list
// (search/list_search.js), which a list script fills with `hub_list_search.set_text`. A company that keeps the Customer list on
// its filter boxes has no such box (`has_box: false`).
function loadList({ desk_origin, framed = false, has_box = true } = {}) {
	const erpnext_onload = vi.fn();
	// The page's window: framed, its `top` is another window and `parent` is Chatwoot's; not framed, its `top` is itself.
	const parent = { postMessage: vi.fn() };
	const window = { open: vi.fn(), parent, top: parent };
	window.self = framed ? window : (window.top = window);
	const listeners = [];
	window.addEventListener = vi.fn((type, listener) => type === "message" && listeners.push(listener));
	window.removeEventListener = vi.fn((type, listener) => listeners.splice(listeners.indexOf(listener), 1));
	const loaded = runDeskScript("customer_list.js", {
		globals: { window },
		frappe: {
			boot: { hub_desk_origin: desk_origin },
			listview_settings: { Customer: { onload: erpnext_onload } },
		},
	});
	const searched = [];
	const listview = has_box ? { hub_list_search: { set_text: (text) => searched.push(text) } } : {};
	const open_list = () => loaded.frappe.listview_settings.Customer.onload(listview);
	open_list();
	// A message as the browser delivers it: from `source` at `origin`, with `data` as Chatwoot sends it (a JSON string).
	const receive = (data, { source = parent, origin = desk_origin } = {}) => {
		for (const listener of [...listeners]) listener({ source, origin, data: typeof data === "string" ? data : JSON.stringify(data) });
	};
	return { listview, searched, erpnext_onload, parent, listeners, open_list, receive };
}

const DESK = "https://desk.example.com";
const FETCH_INFO = "chatwoot-dashboard-app:fetch-info";
const app_context = (data) => ({ event: "appContext", data });
const conversation_of = (phone_number) => ({ meta: { sender: { phone_number } } });

describe("the Customer list", () => {
	it("keeps the ERP's own list setup", () => {
		const { erpnext_onload, listview } = loadList();
		expect(erpnext_onload).toHaveBeenCalledWith(listview);
	});
});

describe("the Customer list inside Chatwoot's Dashboard App tab", () => {
	const framed = (options = {}) => loadList({ framed: true, desk_origin: DESK, ...options });

	it("searches the number of the conversation's contact as Chatwoot sends it, and leaves the form of it to the server", () => {
		const { receive, searched } = framed();
		receive(app_context({ conversation: conversation_of("+15125550142"), contact: {} }));
		expect(searched).toEqual(["+15125550142"]);
	});

	it("takes the number of the contact when the conversation's sender has none", () => {
		const { receive, searched } = framed();
		receive(app_context({ conversation: conversation_of(null), contact: { phone_number: "+15125550142" } }));
		expect(searched).toEqual(["+15125550142"]);
	});

	it("asks Chatwoot for the contact once the list is ready, and only Chatwoot's origin", () => {
		const { parent } = framed();
		expect(parent.postMessage).toHaveBeenCalledTimes(1);
		expect(parent.postMessage).toHaveBeenCalledWith(FETCH_INFO, DESK);
	});

	it.each([
		["a window that is not the frame's parent", { source: {} }],
		["another origin", { origin: "https://evil.example.com" }],
	])("ignores a message from %s", (_name, from) => {
		const { receive, searched } = framed();
		receive(app_context({ conversation: conversation_of("+15125550142") }), from);
		expect(searched).toEqual([]);
	});

	it.each([
		["text that is not JSON", "hello"],
		["JSON that is no object", "null"],
		["another event", { event: "somethingElse", data: { conversation: conversation_of("+15125550142") } }],
		["a context with no data", { event: "appContext" }],
		["a context with no number", app_context({ conversation: conversation_of(null), contact: {} })],
	])("leaves the list as it is for %s", (_name, message) => {
		const { receive, searched } = framed();
		receive(message);
		expect(searched).toEqual([]);
	});

	it("listens for the list that is open now, not for the one before it", () => {
		const { open_list, listeners } = framed();
		open_list();
		expect(listeners).toHaveLength(1);
	});

	it.each([
		["the list is not framed", { framed: false, desk_origin: DESK }],
		["the site has no Desk address", { framed: true, desk_origin: undefined }],
		["the list keeps its filter boxes", { framed: true, desk_origin: DESK, has_box: false }],
	])("does not listen when %s", (_name, options) => {
		const { listeners, parent } = loadList(options);
		expect(listeners).toHaveLength(0);
		expect(parent.postMessage).not.toHaveBeenCalled();
	});
});
