import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

const SUMMARY = {
	customer: {
		name: "Jane Alvarez",
		phone: "+1 512 555 0142",
		email: "jane.alvarez@example.com",
		address: "12 Barton Springs, Austin TX",
	},
	units: [
		{
			serial_no: "F85-JA-0001",
			item_code: "F85",
			item_name: "F85 Treadmill",
			parts_covered: 1,
			labor_covered: 1,
			parts_covered_until: "2028-07-22",
			labor_covered_until: "2027-07-23",
		},
		{
			serial_no: "E35-JA-0007",
			item_code: "E35",
			item_name: null,
			parts_covered: 0,
			labor_covered: 0,
			parts_covered_until: "2026-01-01",
			labor_covered_until: null,
		},
	],
	issues: [
		{ name: "ISS-1", subject: "Belt slips", status: "Open", open: true },
		{ name: "ISS-0", subject: "Old noise", status: "Closed", open: false },
	],
	claims: [{ name: "WC-1" }],
	visits: [{ name: "TASK-1" }, { name: "TASK-2" }],
	rmas: [],
	hidden: [],
};

const load = () => runDeskScript("customer_glance.js").hub_erp.service;

describe("coverage_pill", () => {
	const unit = SUMMARY.units;
	it("is green with the end date while the coverage runs", () => {
		expect(load().coverage_pill(unit[0], "parts", "Parts")).toBe(
			'<span class="indicator-pill green">Parts until 07-22-2028</span>'
		);
	});

	it("is orange with the end date once it ended", () => {
		expect(load().coverage_pill(unit[1], "parts", "Parts")).toBe(
			'<span class="indicator-pill orange">Parts ended 01-01-2026</span>'
		);
	});

	it("is gray when the unit was never covered", () => {
		expect(load().coverage_pill(unit[1], "labor", "Labor")).toBe(
			'<span class="indicator-pill gray">Labor not covered</span>'
		);
	});
});

describe("glance_html", () => {
	it("shows the contact lines", () => {
		const html = load().glance_html(SUMMARY);
		for (const line of ["+1 512 555 0142", "jane.alvarez@example.com", "12 Barton Springs, Austin TX"]) {
			expect(html).toContain(`<div>${line}</div>`);
		}
	});

	it("lists every unit with a link to it and its two pills", () => {
		const html = load().glance_html(SUMMARY);
		expect(html).toContain('<a href="/desk/serial-no/F85-JA-0001">F85-JA-0001</a>');
		expect(html).toContain('<a href="/desk/serial-no/E35-JA-0007">E35-JA-0007</a>');
		expect(html).toContain("Parts until 07-22-2028");
		expect(html).toContain("Parts ended 01-01-2026");
	});

	it("marks the unit and the Issue that are on the screen, and only those", () => {
		const html = load().glance_html(SUMMARY, { serial_no: "F85-JA-0001", issue: "ISS-1" });
		expect(html.match(/This case/g)).toHaveLength(2);
		const unit_row = html.slice(html.indexOf("F85-JA-0001"), html.indexOf("E35-JA-0007"));
		expect(unit_row).toContain("This case");
		expect(html.slice(html.indexOf("E35-JA-0007"), html.indexOf("ISS-1"))).not.toContain("This case");
	});

	it("marks nothing when no case is on the screen", () => {
		expect(load().glance_html(SUMMARY)).not.toContain("This case");
	});

	it("counts the open claims, visits and returns", () => {
		const html = load().glance_html(SUMMARY);
		expect(html).toContain("Open claims: <b>1</b>");
		expect(html).toContain("Open visits: <b>2</b>");
		expect(html).toContain("Open returns: <b>0</b>");
	});

	it("shows a finished case muted", () => {
		const html = load().glance_html(SUMMARY);
		expect(html).toContain('<div class="mb-1 text-muted"><a href="/desk/issue/ISS-0">ISS-0</a> Old noise');
		expect(html).toContain('<div class="mb-1"><a href="/desk/issue/ISS-1">ISS-1</a> Belt slips');
	});

	it("says what a role cannot read instead of showing a false zero", () => {
		const html = load().glance_html({ ...SUMMARY, units: [], hidden: ["Serial No", "RMA"] });
		expect(html).toContain("Not shown, because your roles cannot read it: Serial No, RMA.");
		expect(load().glance_html(SUMMARY)).not.toContain("Not shown");
	});

	it("says so when the customer has no contact, units or cases", () => {
		const html = load().glance_html({ ...SUMMARY, customer: { name: "X" }, units: [], issues: [] });
		expect(html).toContain("No phone, email or address on the customer.");
		expect(html).toContain("No units.");
		expect(html).toContain("No cases.");
	});

	it("escapes what the customer's records say", () => {
		const html = load().glance_html({
			...SUMMARY,
			customer: { name: "X", phone: "<img src=x onerror=1>" },
			issues: [{ name: "ISS-9", subject: '"><script>1</script>', status: "Open", open: true }],
		});
		expect(html).not.toContain("<img");
		expect(html).not.toContain("<script>");
		expect(html).toContain("&lt;img src=x onerror=1&gt;");
	});
});

describe("show_glance", () => {
	const form = (doc, doctype = "Issue", tabs = []) => ({
		doc,
		doctype,
		is_new: () => false,
		dashboard: { add_section: vi.fn() },
		layout: { tabs, wrapper: { find: () => ({ remove: vi.fn() }) } },
	});

	const loadWithCall = (answer) =>
		runDeskScript(["form_section.js", "customer_glance.js"], { frappe: { xcall: vi.fn().mockResolvedValue(answer) } });

	it("asks for the customer once and puts the strip in the dashboard of a form with no tabs", async () => {
		const { hub_erp, frappe } = loadWithCall(SUMMARY);
		const frm = form({ customer: "Jane Alvarez" });
		await hub_erp.service.show_glance(frm, "Jane Alvarez", { serial_no: "F85-JA-0001" });
		expect(frappe.xcall).toHaveBeenCalledOnce();
		expect(frappe.xcall).toHaveBeenCalledWith("hub_erp.service.customer_summary.get", { customer: "Jane Alvarez" });
		const [html, title, css_class] = frm.dashboard.add_section.mock.calls[0];
		expect(title).toBe("Customer at a glance");
		expect(css_class).toBe("hub-glance-holder");
		expect(html).toContain("This case");
	});

	it("asks for nothing on a new form or with no customer", async () => {
		const { hub_erp, frappe } = loadWithCall(SUMMARY);
		const fresh = { ...form({ customer: "Jane Alvarez" }), is_new: () => true };
		await hub_erp.service.show_glance(fresh, "Jane Alvarez", {});
		await hub_erp.service.show_glance(form({ customer: null }), null, {});
		expect(frappe.xcall).not.toHaveBeenCalled();
	});

	it("drops an answer for a customer the form has moved away from", async () => {
		const { hub_erp } = loadWithCall(SUMMARY);
		const frm = form({ customer: "Marcus Lee" });
		await hub_erp.service.show_glance(frm, "Jane Alvarez", {});
		expect(frm.dashboard.add_section).not.toHaveBeenCalled();
	});

	it("shows nothing when the call fails", async () => {
		const { hub_erp } = runDeskScript(["form_section.js", "customer_glance.js"], {
			frappe: { xcall: vi.fn().mockRejectedValue(new Error("no")) },
		});
		const frm = form({ customer: "Jane Alvarez" });
		await expect(hub_erp.service.show_glance(frm, "Jane Alvarez", {})).resolves.toBeUndefined();
		expect(frm.dashboard.add_section).not.toHaveBeenCalled();
	});

	it("puts the strip at the top of the first tab of a tabbed form, the Customer", async () => {
		const prependTo = vi.fn();
		const $ = vi.fn(() => ({ prependTo }));
		const { hub_erp } = runDeskScript(["form_section.js", "customer_glance.js"], {
			globals: { $ },
			frappe: { xcall: vi.fn().mockResolvedValue(SUMMARY) },
		});
		const details = { wrapper: "details tab" };
		const frm = form({ name: "Jane Alvarez" }, "Customer", [details, { wrapper: "connections tab" }]);
		await hub_erp.service.show_glance(frm, "Jane Alvarez", {});
		expect(frm.dashboard.add_section).not.toHaveBeenCalled();
		expect(prependTo).toHaveBeenCalledWith("details tab");
		const html = $.mock.calls[0][0];
		expect(html).toContain("hub-glance-holder");
		expect(html).toContain("Customer at a glance");
		expect(html).toContain("F85-JA-0001");
	});

	it("reads the customer of a Customer form from its name", async () => {
		const { hub_erp } = loadWithCall(SUMMARY);
		const frm = form({ name: "Jane Alvarez" }, "Customer");
		await hub_erp.service.show_glance(frm, "Jane Alvarez", {});
		expect(frm.dashboard.add_section).toHaveBeenCalledOnce();
	});
});
