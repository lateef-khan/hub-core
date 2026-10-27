import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

function load({ frappe } = {}) {
	const service = { show_coverage: vi.fn(), show_glance: vi.fn() };
	const loaded = runDeskScript("issue.js", { globals: { hub_erp: { service } }, frappe });
	return { ...loaded, service, handlers: loaded.form_handlers.Issue };
}

function form(doc, { is_new = false } = {}) {
	return {
		doc,
		is_new: () => is_new,
		set_query: vi.fn(),
		add_custom_button: vi.fn(),
		set_value: vi.fn(),
	};
}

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
		expect(buttons(frm)).toEqual([["Warranty Claim", "Create"]]);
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

describe("the Create menu", () => {
	it("offers Warranty Claim on a saved Issue that is not Closed", () => {
		const { handlers } = load();
		const open = form({ customer: "C", status: "Open" });
		handlers.refresh(open);
		expect(buttons(open)).toEqual([["Warranty Claim", "Create"]]);
		const closed = form({ customer: "C", status: "Closed" });
		handlers.refresh(closed);
		expect(buttons(closed)).toEqual([]);
		const fresh = form({ customer: "C", status: "Open" }, { is_new: true });
		handlers.refresh(fresh);
		expect(buttons(fresh)).toEqual([]);
	});
});
