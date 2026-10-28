import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// `path` is what the Case path call answers: nothing for a case with no claim.
function load({ frappe, path } = {}) {
	const service = {
		show_coverage: vi.fn(),
		show_glance: vi.fn(),
		show_case_path: vi.fn().mockResolvedValue(path),
		solve_remotely: vi.fn(),
	};
	const loaded = runDeskScript("issue.js", { globals: { hub_erp: { service } }, frappe });
	return { ...loaded, service, handlers: loaded.form_handlers.Issue };
}

function form(doc, { is_new = false, dirty = false } = {}) {
	return {
		doc,
		is_new: () => is_new,
		is_dirty: () => dirty,
		save: vi.fn().mockResolvedValue(undefined),
		set_query: vi.fn(),
		add_custom_button: vi.fn(),
		set_value: vi.fn(),
	};
}

// Desk's `__` fills {0}, {1}...
const fill = (text, args = []) => text.replace(/\{(\d+)\}/g, (_, index) => args[index]);

const buttons = (frm) => frm.add_custom_button.mock.calls.map(([label, , group]) => [label, group]);

describe("the Serial No picker", () => {
	const filtersOf = (frm) => {
		const [fieldname, query] = frm.set_query.mock.calls[0];
		expect(fieldname).toBe("serial_no");
		return query().filters;
	};

	it("offers only the units of the customer on the Issue", () => {
		const { handlers } = load();
		const frm = form({ customer: "Jane Alvarez" });
		handlers.setup(frm);
		expect(filtersOf(frm)).toEqual({ customer: "Jane Alvarez" });
	});

	it("follows the customer when it is changed after the picker was set up", () => {
		const { handlers } = load();
		const frm = form({ customer: "Jane Alvarez" });
		handlers.setup(frm);
		frm.doc.customer = "Marcus Lee";
		expect(filtersOf(frm)).toEqual({ customer: "Marcus Lee" });
	});

	it("offers every unit while the Issue has no customer", () => {
		const { handlers } = load();
		const frm = form({ customer: null });
		handlers.setup(frm);
		expect(filtersOf(frm)).toEqual({});
	});
});

describe("a case made from a unit", () => {
	it("takes the unit's owner as its customer", async () => {
		const get_value = vi.fn().mockResolvedValue({ message: { customer: "Jane Alvarez" } });
		const { handlers } = load({ frappe: { db: { get_value } } });
		const frm = form({ serial_no: "T85-JA-0001", customer: null }, { is_new: true });
		await handlers.onload(frm);
		expect(get_value).toHaveBeenCalledWith("Serial No", "T85-JA-0001", "customer");
		expect(frm.set_value).toHaveBeenCalledWith("customer", "Jane Alvarez");
	});
});

describe("the strip and the coverage", () => {
	it("shows the customer at a glance for this unit and this case", () => {
		const { handlers, service } = load();
		const frm = form({ name: "ISS-1", customer: "Jane Alvarez", serial_no: "F85-JA-0001", status: "Open" });
		handlers.refresh(frm);
		expect(service.show_coverage).toHaveBeenCalledWith(frm);
		expect(service.show_glance).toHaveBeenCalledWith(frm, "Jane Alvarez", {
			serial_no: "F85-JA-0001",
			issue: "ISS-1",
		});
	});
});

describe("Open chat", () => {
	it("opens the conversation in a new tab that cannot reach back", () => {
		const { handlers, sandbox } = load();
		const frm = form({ customer: "C", status: "Open", conversation_url: "https://chat.example.com/c/42" });
		handlers.refresh(frm);
		const [label, click] = frm.add_custom_button.mock.calls[0];
		expect(label).toBe("Open chat");
		click();
		expect(sandbox.window.open).toHaveBeenCalledWith("https://chat.example.com/c/42", "_blank", "noopener");
	});

	it("is not offered without a conversation", () => {
		const { handlers } = load();
		const frm = form({ customer: "C", status: "Open", conversation_url: null });
		handlers.refresh(frm);
		expect(buttons(frm)).toEqual([
			["Pick a serial", undefined],
			["Send items", undefined],
			["Warranty Claim", "Create"],
		]);
	});

	it.each(["javascript:alert(1)", "data:text/html,<script>1</script>", "ftp://x", "//evil.example", "", null])(
		"is not a link for %j, which is not a web address",
		(url) => {
			const { hub_erp } = runDeskScript("issue.js", { globals: { hub_erp: { service: {} } } });
			expect(hub_erp.service.chat_url(url)).toBeNull();
		}
	);

	it("takes http and https addresses, ignoring spaces around them", () => {
		const { hub_erp } = runDeskScript("issue.js", { globals: { hub_erp: { service: {} } } });
		expect(hub_erp.service.chat_url("  http://chat.local/c/1 ")).toBe("http://chat.local/c/1");
		expect(hub_erp.service.chat_url("HTTPS://chat.example.com")).toBe("HTTPS://chat.example.com");
	});
});

describe("the buttons of a case", () => {
	it("offers Send items and Warranty Claim on a saved Issue that is not Closed, after the serial picker", () => {
		const { handlers } = load();
		const open = form({ customer: "C", status: "Open", serial_no: "T85-JA-0001" });
		handlers.refresh(open);
		expect(buttons(open)).toEqual([
			["Change serial", undefined],
			["Send items", undefined],
			["Warranty Claim", "Create"],
		]);
	});

	it("offers a Closed Issue nothing", () => {
		const { handlers } = load();
		const closed = form({ customer: "C", status: "Closed" });
		handlers.refresh(closed);
		expect(buttons(closed)).toEqual([]);
	});

	it("offers a new Issue the serial picker only, since a claim is made from a saved case", () => {
		const { handlers } = load();
		const fresh = form({ customer: "C", status: "Open" }, { is_new: true });
		handlers.refresh(fresh);
		expect(buttons(fresh)).toEqual([["Pick a serial", undefined]]);
	});

	it("opens the registered serials of the case from the serial button", () => {
		const pick_serial = vi.fn();
		const service = { show_coverage: vi.fn(), show_glance: vi.fn(), show_case_path: vi.fn().mockResolvedValue(), pick_serial };
		const { form_handlers } = runDeskScript("issue.js", { globals: { hub_erp: { service } } });
		const frm = form({ customer: "C", status: "Open" });
		form_handlers.Issue.refresh(frm);
		frm.add_custom_button.mock.calls[0][1]();
		expect(pick_serial).toHaveBeenCalledWith(frm);
	});
});

describe("Send items", () => {
	function open(doc, { dirty = false } = {}) {
		const pick = vi.fn();
		const xcall = vi.fn().mockResolvedValue({ claim: "SER-WRN-1", sales_order: "SAL-ORD-1" });
		const set_route = vi.fn();
		const { hub_erp } = runDeskScript("issue.js", {
			globals: { __: fill, hub_erp: { service: {}, item_explorer: { pick } } },
			frappe: { require: vi.fn().mockResolvedValue(), xcall, set_route, show_alert: vi.fn() },
		});
		const frm = { doc, is_dirty: () => dirty, save: vi.fn().mockResolvedValue() };
		return { pick, xcall, set_route, frm, send_items: () => hub_erp.service.send_items(frm) };
	}

	it("opens the item picker on the serial and customer of the case", async () => {
		const { pick, send_items } = open({ name: "ISS-1", serial_no: "T85-JA-0001", customer: "Jane Alvarez" });
		await send_items();
		expect(pick).toHaveBeenCalledOnce();
		expect(pick.mock.calls[0][0]).toMatchObject({
			title: "Send items · ISS-1",
			serial_no: "T85-JA-0001",
			customer: "Jane Alvarez",
			quote_args: { issue: "ISS-1" },
			primary_label: "Create claim and order",
		});
	});

	it("saves a changed case first, since the claim is made from the saved case", async () => {
		const { frm, pick, send_items } = open({ name: "ISS-1" }, { dirty: true });
		await send_items();
		expect(frm.save).toHaveBeenCalled();
		expect(pick).toHaveBeenCalled();
	});

	it("makes the claim and the order from the picks, then opens the order", async () => {
		const { pick, xcall, set_route, send_items } = open({ name: "ISS-1" });
		await send_items();
		const { onDone } = pick.mock.calls[0][0];
		const dialog = { hide: vi.fn() };
		await onDone([{ item_code: "P-BELT", item_name: "Running belt T85", qty: 2, stock_uom: "Nos" }], dialog);
		expect(xcall).toHaveBeenCalledWith("hub_erp.service.send_items.send", {
			issue: "ISS-1",
			items: [{ item_code: "P-BELT", qty: 2 }],
		});
		expect(dialog.hide).toHaveBeenCalled();
		expect(set_route).toHaveBeenCalledWith("Form", "Sales Order", "SAL-ORD-1");
	});
});

describe("the next-step buttons", () => {
	const flush = () => new Promise((resolve) => setTimeout(resolve));
	const CLAIM_PATH = { claim: "WC-1", next: "order", steps: [] };
	const top = (frm) =>
		buttons(frm)
			.map(([label]) => label)
			.filter((label) => ["Solved remotely", "Book visit"].includes(label));

	it("shows the case path bar for the case", async () => {
		const { handlers, service } = load();
		const frm = form({ name: "ISS-1", customer: "C", status: "Open" });
		handlers.refresh(frm);
		expect(service.show_case_path).toHaveBeenCalledWith(frm);
	});

	it("offers Solved remotely and Book visit on an open case that has no claim", async () => {
		const { handlers } = load();
		const frm = form({ name: "ISS-1", customer: "C", status: "Open" });
		handlers.refresh(frm);
		await flush();
		expect(top(frm)).toEqual(["Solved remotely", "Book visit"]);
	});

	it("offers only Book visit once the case has a claim", async () => {
		const { handlers } = load({ path: CLAIM_PATH });
		const frm = form({ name: "ISS-1", customer: "C", status: "Open" });
		handlers.refresh(frm);
		await flush();
		expect(top(frm)).toEqual(["Book visit"]);
	});

	it.each(["Resolved", "Closed"])("offers neither on a %s case", async (status) => {
		const { handlers } = load();
		const frm = form({ name: "ISS-1", customer: "C", status });
		handlers.refresh(frm);
		await flush();
		expect(top(frm)).toEqual([]);
	});

	it("offers neither on a case that is not saved yet", async () => {
		const { handlers } = load();
		const frm = form({ customer: "C", status: "Open" }, { is_new: true });
		handlers.refresh(frm);
		await flush();
		expect(top(frm)).toEqual([]);
	});

	it("offers nothing to a form that has moved to another case before the answer came", async () => {
		const { handlers } = load();
		const frm = form({ name: "ISS-1", customer: "C", status: "Open" });
		handlers.refresh(frm);
		frm.doc.name = "ISS-2";
		await flush();
		expect(top(frm)).toEqual([]);
	});

	it("opens the dialog of Solved remotely for this case", async () => {
		const { handlers, service } = load();
		const frm = form({ name: "ISS-1", customer: "C", status: "Open" });
		handlers.refresh(frm);
		await flush();
		frm.add_custom_button.mock.calls.find(([label]) => label === "Solved remotely")[1]();
		expect(service.solve_remotely).toHaveBeenCalledWith(frm);
	});

	it("opens the visit that the server makes for the case, after saving a changed form", async () => {
		const open_mapped_doc = vi.fn();
		const { handlers } = load({ frappe: { model: { open_mapped_doc } } });
		const frm = form({ name: "ISS-1", customer: "C", status: "Open" }, { dirty: true });
		handlers.refresh(frm);
		await flush();
		frm.add_custom_button.mock.calls.find(([label]) => label === "Book visit")[1]();
		await flush();
		expect(frm.save).toHaveBeenCalledOnce();
		expect(open_mapped_doc).toHaveBeenCalledWith({ method: "hub_erp.service.visits.make_task_of_issue", frm });
	});
});
