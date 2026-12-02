import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// coverage_pill.js draws the pills; the picker only places them.
const coverage_pill = (row) => `[${row.component}:${row.covered}]`;
const load = () => runDeskScript("serial_picker.js", { globals: { hub_erp: { service: { coverage_pill } } } }).hub_erp.service;

const UNITS = [
	{
		serial_no: "T85-JA-0001",
		item_code: "T85",
		item_name: "T85 Treadmill",
		components: [
			{ component: "Frame", covered: 1, covered_until: "2028-07-22", lifetime: 0 },
			{ component: "Motor", covered: 0, covered_until: "2026-01-01", lifetime: 0 },
		],
	},
	{ serial_no: "E35-JA-0007", item_code: "E35", item_name: null, components: [] },
];

describe("the rows of registered serials", () => {
	it("says there are none for a customer with no unit", () => {
		expect(load().serial_rows([], "")).toBe('<div class="text-muted">No registered serials.</div>');
	});

	it("lists each serial with its model and a pill for each component, or Not covered when it has none", () => {
		const html = load().serial_rows(UNITS, "");
		expect(html).toContain("<b>T85-JA-0001</b> <span class=\"text-muted\">T85 Treadmill</span>");
		expect(html).toContain("[Frame:1] [Motor:0]");
		expect(html).toContain("<b>E35-JA-0007</b> <span class=\"text-muted\">E35</span>");
		expect(html).toContain('<span class="indicator-pill gray">Not covered</span>');
	});

	it("gives each serial a Pick button, except the one on the case, which says so", () => {
		const html = load().serial_rows(UNITS, "T85-JA-0001");
		expect(html).not.toContain('data-serial="T85-JA-0001"');
		expect(html).toContain('<span class="indicator-pill blue">This case</span>');
		expect(html).toContain('data-serial="E35-JA-0007"');
	});

	it("writes a serial that holds markup as text", () => {
		const html = load().serial_rows([{ ...UNITS[0], serial_no: '"><script>1</script>' }], "");
		expect(html).not.toContain("<script>");
	});
});

// The framework's link search answers `value` and a `description` of the search fields: the model, then the customer.
const FOUND = [
	{ value: "T85-JA-0001", description: "T85, T85 Treadmill, PARAMOUNT SPORTS" },
	{ value: "T85-JA-0010", description: "T85, T85 Treadmill, Jane Alvarez" },
];

describe("the rows the search found", () => {
	it("shows each serial with its model and customer and a Pick button", () => {
		const html = load().found_serial_rows(FOUND, "");
		expect(html).toContain('<b>T85-JA-0001</b> <span class="text-muted">T85, T85 Treadmill, PARAMOUNT SPORTS</span>');
		expect(html).toContain('data-serial="T85-JA-0010"');
	});

	it("says This case for the serial on the case, with no Pick button", () => {
		const html = load().found_serial_rows(FOUND, "T85-JA-0001");
		expect(html).not.toContain('data-serial="T85-JA-0001"');
		expect(html).toContain('<span class="indicator-pill blue">This case</span>');
	});

	it("writes a description that holds markup as text", () => {
		const html = load().found_serial_rows([{ value: "X", description: "<script>1</script>" }], "");
		expect(html).not.toContain("<script>");
	});
});

describe("a serial that is not known yet", () => {
	it("is a typed serial that none of the rows found is", () => {
		expect(load().is_new_serial("T85-JA-9999", FOUND)).toBe(true);
		expect(load().is_new_serial("T85-JA-00", FOUND)).toBe(true);
	});

	it("is not a serial one of the rows is, whatever the case or the spaces", () => {
		expect(load().is_new_serial(" t85-ja-0001 ", FOUND)).toBe(false);
	});

	it("is not an empty box", () => {
		expect(load().is_new_serial("  ", [])).toBe(false);
	});
});

describe("picking a serial", () => {
	beforeEach(() => vi.useFakeTimers());
	afterEach(() => vi.useRealTimers());

	function open({ frm, units = UNITS, found = FOUND, takeable = [] }) {
		const handlers = {};
		const listeners = { input: [], keydown: [] };
		const list = { html: vi.fn(), on: vi.fn((_event, _selector, handler) => (handlers.click = handler)) };
		const results = { html: vi.fn(), empty: vi.fn(), on: vi.fn((_event, _selector, handler) => (handlers.pick = handler)) };
		const primary = { toggle: vi.fn(), hide: vi.fn() };
		const typed = { search: "" };
		const input = { on: vi.fn((event, handler) => listeners[event].push(handler)), val: () => typed.search };
		const dialog = {
			fields_dict: { list: { $wrapper: list }, results: { $wrapper: results }, search: { $input: input } },
			get_value: (name) => (name === "search" ? typed.search : "Jane Alvarez"),
			get_primary_btn: () => primary,
			show: vi.fn(),
			hide: vi.fn(),
		};
		const Dialog = vi.fn(function (config) {
			dialog.config = config;
			return dialog;
		});
		const answers = {
			"frappe.desk.search.search_link": () => found,
			"hub_erp.service.registration.can_take_over_many": () => takeable,
		};
		const server = vi.fn((method, args) => Promise.resolve(method in answers ? answers[method](args) : { units }));
		const { hub_erp } = runDeskScript(["search/search_box.js", "serial_picker.js"], {
			// Desk's `__` fills {0}, {1}...
			globals: {
				hub_erp: { service: { coverage_pill, register_serial: vi.fn() } },
				__: (text, args = []) => text.replace(/\{(\d+)\}/g, (_, index) => args[index]),
			},
			server,
			frappe: {
				ui: { Dialog },
				utils: { escape_html: (text) => String(text).replace(/</g, "&lt;") },
			},
		});
		hub_erp.service.pick_serial(frm);
		// A person types, then stops for longer than the box waits.
		const type = async () => {
			for (const listener of listeners.input) listener();
			await vi.advanceTimersByTimeAsync(300);
		};
		return { dialog, list, results, primary, typed, handlers, type, server, service: hub_erp.service };
	}

	it("lists the units of the customer on the case with customer_summary.get", async () => {
		const frm = { doc: { customer: "Jane Alvarez", serial_no: "" }, set_value: vi.fn() };
		const { server, list } = open({ frm });
		await Promise.resolve();
		expect(server).toHaveBeenCalledWith("hub_erp.service.customer_summary.get", { customer: "Jane Alvarez" });
		await vi.waitFor(() => expect(list.html).toHaveBeenCalled());
	});

	it("puts the picked serial on the case, with its customer when the case has none", async () => {
		const frm = { doc: { customer: "", serial_no: "" }, set_value: vi.fn().mockResolvedValue() };
		const { handlers, dialog } = open({ frm });
		handlers.click({ currentTarget: { dataset: { serial: "T85-JA-0001" } } });
		await vi.waitFor(() => expect(frm.set_value).toHaveBeenCalledWith("serial_no", "T85-JA-0001"));
		expect(frm.set_value).toHaveBeenCalledWith("customer", "Jane Alvarez");
		expect(dialog.hide).toHaveBeenCalled();
	});

	it("opens the Register dialog from Register a serial and puts the new serial on the case", async () => {
		const frm = { doc: { customer: "Jane Alvarez", serial_no: "" }, set_value: vi.fn().mockResolvedValue() };
		const { dialog, service } = open({ frm });
		dialog.config.primary_action();
		const [{ customer, onDone }] = service.register_serial.mock.calls[0];
		expect(customer).toBe("Jane Alvarez");
		onDone({ serial_no: "T85-KW-0777" }, "Ken Wu");
		await vi.waitFor(() => expect(frm.set_value).toHaveBeenCalledWith("serial_no", "T85-KW-0777"));
		expect(frm.set_value).toHaveBeenCalledWith("customer", "Ken Wu");
	});

	it("hides Register a serial until a serial is typed", () => {
		const { primary } = open({ frm: { doc: { customer: "", serial_no: "" }, set_value: vi.fn() } });
		expect(primary.hide).toHaveBeenCalled();
	});

	it("searches every serial of Serial No by the typed text, not only the customer's", async () => {
		const frm = { doc: { customer: "Jane Alvarez", serial_no: "" }, set_value: vi.fn() };
		const { type, typed, server, results } = open({ frm });
		typed.search = "T85-JA-0001";
		await type();
		expect(server).toHaveBeenCalledWith("frappe.desk.search.search_link", {
			doctype: "Serial No",
			txt: "T85-JA-0001",
			page_length: 10,
		});
		await vi.waitFor(() => expect(results.html.mock.calls.at(-1)[0]).toContain("PARAMOUNT SPORTS"));
	});

	it("asks the link search once for what is typed, as the serial typed comes first when there is one", async () => {
		const frm = { doc: { customer: "", serial_no: "" }, set_value: vi.fn() };
		const { type, typed, primary, server, results } = open({ frm });
		typed.search = "t85-ja-0001";
		await type();
		await vi.waitFor(() => expect(primary.toggle).toHaveBeenLastCalledWith(false));
		expect(server.mock.calls.filter(([method]) => method === "frappe.desk.search.search_link")).toHaveLength(1);
		expect(results.html.mock.calls.at(-1)[0]).toContain('data-serial="T85-JA-0001"');
	});

	it("hides Register a serial as soon as the typed serial changes", async () => {
		const frm = { doc: { customer: "", serial_no: "" }, set_value: vi.fn() };
		const { type, typed, primary } = open({ frm, found: [] });
		typed.search = "T85-KW-0777";
		primary.hide.mockClear();
		await type();
		expect(primary.hide).toHaveBeenCalled();
	});

	it("puts a serial found by the search on the case without changing its customer", async () => {
		const frm = { doc: { customer: "Jane Alvarez", serial_no: "" }, set_value: vi.fn().mockResolvedValue() };
		const { handlers, dialog } = open({ frm });
		handlers.pick({ currentTarget: { dataset: { serial: "T85-JA-0001" } } });
		await vi.waitFor(() => expect(frm.set_value).toHaveBeenCalledWith("serial_no", "T85-JA-0001"));
		expect(frm.set_value).not.toHaveBeenCalledWith("customer", expect.anything());
		expect(dialog.hide).toHaveBeenCalled();
	});

	it("offers Register a serial for a serial the search does not find, and opens it with that serial", async () => {
		const frm = { doc: { customer: "Jane Alvarez", serial_no: "" }, set_value: vi.fn().mockResolvedValue() };
		const { type, typed, primary, dialog, service, results } = open({ frm, found: [] });
		typed.search = " T85-KW-0777 ";
		await type();
		await vi.waitFor(() => expect(primary.toggle).toHaveBeenLastCalledWith(true));
		expect(results.html.mock.calls.at(-1)[0]).toContain("T85-KW-0777 is not a known serial yet.");
		dialog.config.primary_action();
		expect(service.register_serial.mock.calls[0][0]).toMatchObject({ customer: "Jane Alvarez", serial_no: "T85-KW-0777" });
	});

	it("does not offer Register a serial for a serial the search finds", async () => {
		const frm = { doc: { customer: "", serial_no: "" }, set_value: vi.fn() };
		const { type, typed, primary } = open({ frm, takeable: ["T85-JA-0001"] });
		typed.search = "T85-JA-0001";
		await type();
		await vi.waitFor(() => expect(primary.toggle).toHaveBeenLastCalledWith(false));
	});

	it("asks the server once which rows found can be taken over, and gives only those a Register button", async () => {
		const frm = { doc: { customer: "", serial_no: "" }, set_value: vi.fn() };
		const { type, typed, results, server } = open({ frm, takeable: ["T85-JA-0001"] });
		typed.search = "T85-JA-00";
		await type();
		await vi.waitFor(() => expect(results.html.mock.calls.at(-1)[0]).toContain('data-register="1"'));
		expect(server.mock.calls.filter(([method]) => method === "hub_erp.service.registration.can_take_over_many")).toEqual([
			["hub_erp.service.registration.can_take_over_many", { serial_nos: ["T85-JA-0001", "T85-JA-0010"] }],
		]);
		const html = results.html.mock.calls.at(-1)[0];
		expect(html).toContain('data-serial="T85-JA-0001" data-register="1"');
		expect(html).not.toContain('data-serial="T85-JA-0010" data-register="1"');
	});

	it("opens the Register dialog with a row's serial from its Register button, and puts it on the case", async () => {
		const frm = { doc: { customer: "Jane Alvarez", serial_no: "" }, set_value: vi.fn().mockResolvedValue() };
		const { handlers, service } = open({ frm });
		handlers.pick({ currentTarget: { dataset: { serial: "T85-JA-0001", register: "1" } } });
		const [{ customer, serial_no, onDone }] = service.register_serial.mock.calls[0];
		expect({ customer, serial_no }).toEqual({ customer: "Jane Alvarez", serial_no: "T85-JA-0001" });
		onDone({ serial_no: "T85-JA-0001" }, "Jane Alvarez");
		await vi.waitFor(() => expect(frm.set_value).toHaveBeenCalledWith("serial_no", "T85-JA-0001"));
	});

	it("does not ask the server when the search finds nothing", async () => {
		const frm = { doc: { customer: "", serial_no: "" }, set_value: vi.fn() };
		const { type, typed, primary, server } = open({ frm, found: [] });
		typed.search = "T85-KW-0777";
		await type();
		await vi.waitFor(() => expect(primary.toggle).toHaveBeenLastCalledWith(true));
		expect(server.mock.calls.filter(([method]) => method === "hub_erp.service.registration.can_take_over_many")).toHaveLength(0);
	});

	it("drops the answer of an older search when a newer one has been typed", async () => {
		const frm = { doc: { customer: "", serial_no: "" }, set_value: vi.fn() };
		const { type, typed, results, server } = open({ frm });
		let release;
		const held = new Promise((resolve) => (release = resolve));
		const answer = server.getMockImplementation();
		let asked = 0;
		server.mockImplementation((method, args) =>
			method === "hub_erp.service.registration.can_take_over_many" && ++asked === 1 ? held : answer(method, args)
		);

		typed.search = "T85-JA-0001";
		await type();
		typed.search = "T85-JA-0010";
		await type();
		await vi.waitFor(() => expect(asked).toBe(2));
		await vi.advanceTimersByTimeAsync(0);
		release(["T85-JA-0001"]);
		await vi.advanceTimersByTimeAsync(0);

		expect(results.html.mock.calls.at(-1)[0]).not.toContain("data-register");
	});

	it("shows only the answer to the newest text when an older answer comes back last", async () => {
		const frm = { doc: { customer: "", serial_no: "" }, set_value: vi.fn() };
		const answers = {};
		const { type, typed, results, server } = open({ frm });
		server.mockImplementation((method, args) =>
			method === "frappe.desk.search.search_link"
				? new Promise((resolve) => (answers[args.txt] = resolve))
				: Promise.resolve(method === "hub_erp.service.registration.can_take_over_many" ? [] : { units: [] })
		);
		typed.search = "T85";
		await type();
		typed.search = "T85-JA-0010";
		await type();
		answers["T85-JA-0010"]([FOUND[1]]);
		answers["T85"](FOUND);
		await vi.advanceTimersByTimeAsync(0);

		expect(results.html.mock.calls.at(-1)[0]).toContain("T85-JA-0010");
		expect(results.html.mock.calls.at(-1)[0]).not.toContain("T85-JA-0001");
	});
});
