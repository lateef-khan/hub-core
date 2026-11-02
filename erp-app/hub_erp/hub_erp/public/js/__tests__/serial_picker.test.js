import { describe, expect, it, vi } from "vitest";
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

describe("picking a serial", () => {
	function open({ frm, units = UNITS }) {
		const handlers = {};
		const list = { html: vi.fn(), on: vi.fn((_event, _selector, handler) => (handlers.click = handler)) };
		const dialog = {
			fields_dict: { list: { $wrapper: list } },
			get_value: () => "Jane Alvarez",
			show: vi.fn(),
			hide: vi.fn(),
		};
		const Dialog = vi.fn(function (config) {
			dialog.config = config;
			return dialog;
		});
		const xcall = vi.fn().mockResolvedValue({ units });
		const { hub_erp } = runDeskScript("serial_picker.js", {
			globals: { hub_erp: { service: { coverage_pill, register_serial: vi.fn() } } },
			frappe: { ui: { Dialog }, xcall },
		});
		hub_erp.service.pick_serial(frm);
		return { dialog, list, handlers, xcall, service: hub_erp.service };
	}

	it("lists the units of the customer on the case with customer_summary.get", async () => {
		const frm = { doc: { customer: "Jane Alvarez", serial_no: "" }, set_value: vi.fn() };
		const { xcall, list } = open({ frm });
		await Promise.resolve();
		expect(xcall).toHaveBeenCalledWith("hub_erp.service.customer_summary.get", { customer: "Jane Alvarez" });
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
});
