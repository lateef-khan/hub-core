import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The words of the design's example: Case done, Claim done, Order done, Shipped next, Visit only if needed.
const PATH = {
	claim: "SER-WRN-1",
	next: "shipped",
	steps: [
		{ key: "case", state: "done", doctype: "Issue", name: "ISS-1", action: null, this: true },
		{ key: "claim", state: "done", doctype: "Warranty Claim", name: "SER-WRN-1", action: null, this: false },
		{ key: "order", state: "done", doctype: "Sales Order", name: "SAL-ORD-1", action: "submit_order", this: false },
		{ key: "shipped", state: "next", doctype: null, name: null, action: "ship", this: false },
		{ key: "visit", state: "optional", doctype: null, name: null, action: "book_visit", this: false },
	],
};

const load = (frappe) => runDeskScript(["form_section.js", "case_path.js"], { frappe }).hub_erp.service;

describe("case_path_html", () => {
	const html = load().case_path_html(PATH);
	const step = (key) => html.split('class="hub-case-step"').find((part) => part.startsWith(` data-step="${key}"`));

	it("draws the five steps in order", () => {
		const keys = [...html.matchAll(/data-step="(\w+)"/g)].map(([, key]) => key);
		expect(keys).toEqual(["case", "claim", "order", "shipped", "visit"]);
	});

	it("gives each done step a tick and a link to its record, and marks the record on the screen", () => {
		expect(step("case")).toContain("&check; Case (this)");
		expect(step("case")).toContain('href="/desk/issue/ISS-1"');
		expect(step("claim")).toContain('href="/desk/warranty-claim/SER-WRN-1"');
		expect(step("claim")).not.toContain("(this)");
	});

	it("says what to do on the next step, and that a visit is only if needed", () => {
		expect(step("shipped")).toContain('data-state="next"');
		expect(step("shipped")).toContain("Ship items &rarr;");
		expect(step("visit")).toContain("if needed");
		expect(step("visit")).not.toContain("Book visit");
	});

	it("says to finish a visit that is booked, and links it", () => {
		const booked = load().case_path_html({
			steps: [{ key: "visit", state: "next", doctype: "Task", name: "TASK-1", action: "finish_visit" }],
		});
		expect(booked).toContain('href="/desk/task/TASK-1"');
		expect(booked).toContain("TASK-1</a> Finish visit &rarr;");
		expect(booked).not.toContain("Book visit");
	});

	it("says a step the user may not read is not shown", () => {
		const hidden = load().case_path_html({ steps: [{ key: "order", state: "hidden", doctype: null, name: null }] });
		expect(hidden).toContain("not shown to your role");
	});

	it("writes a record's name as text, not as markup", () => {
		const evil = load().case_path_html({
			steps: [{ key: "claim", state: "done", doctype: "Warranty Claim", name: "<img src=x onerror=1>" }],
		});
		expect(evil).toContain("&lt;img src=x onerror=1&gt;");
		expect(evil).not.toContain("<img");
	});
});

describe("the Claim step when the Issue has more than one claim", () => {
	// Frappe's `__` fills `{0}` and `{1}` from the list; the shared fake does not.
	const fill = (text, args) => (args ? text.replace(/{(\d+)}/g, (_, index) => args[index]) : text);
	const loadFilled = () => runDeskScript(["form_section.js", "case_path.js"], { globals: { __: fill } }).hub_erp.service;
	const claimStep = (path) => {
		const html = loadFilled().case_path_html(path);
		return html.split('class="hub-case-step"').find((part) => part.startsWith(' data-step="claim"'));
	};
	const tries = (position, count) => ({ ...PATH, issue: "ISS-1", claim_position: position, claim_count: count });

	it("is exactly as it was with one claim", () => {
		for (const path of [PATH, tries(null, null), tries(1, 1)]) {
			expect(claimStep(path)).toContain("&check; Claim</b>");
			expect(claimStep(path)).not.toContain(" of ");
			expect(claimStep(path)).not.toContain("earlier tries");
		}
	});

	it("reads Claim 2 of 2 on the newer claim, with a link to the Issue's claims", () => {
		expect(claimStep(tries(2, 2))).toContain("&check; Claim 2 of 2</b>");
		expect(claimStep(tries(2, 2))).toContain('<a href="/desk/warranty-claim?issue=ISS-1"');
		expect(claimStep(tries(2, 2))).toContain(">earlier tries</a>");
	});

	it("reads Claim 1 of 2 on the older claim's own form, keeps the claim's own link and the (this) mark, and has no earlier tries link", () => {
		const step = claimStep({ ...tries(1, 2), steps: PATH.steps.map((s) => (s.key === "claim" ? { ...s, this: true } : s)) });
		expect(step).toContain("Claim 1 of 2 (this)");
		expect(step).toContain('href="/desk/warranty-claim/SER-WRN-1"');
		expect(step).not.toContain("earlier tries");
	});

	it("leaves the other steps as they are", () => {
		const html = loadFilled().case_path_html(tries(2, 3));
		expect(html.match(/earlier tries/g)).toHaveLength(1);
		expect(html).toContain("Ship items &rarr;");
	});
});

describe("show_case_path", () => {
	const form = (doc = { name: "ISS-1" }, tabs = []) => ({
		doc,
		doctype: "Issue",
		is_new: () => false,
		dashboard: { add_section: vi.fn() },
		layout: { tabs, wrapper: { find: vi.fn(() => ({ remove: vi.fn() })) } },
	});

	it("asks for the path of this record and puts the bar in the dashboard", async () => {
		const xcall = vi.fn().mockResolvedValue(PATH);
		const frm = form();
		const path = await load({ xcall }).show_case_path(frm);
		expect(xcall).toHaveBeenCalledWith("hub_erp.service.case_path.case_path", { doctype: "Issue", name: "ISS-1" });
		const [html, title, holder] = frm.dashboard.add_section.mock.calls[0];
		expect([title, holder]).toEqual(["Case path", "hub-case-path-holder"]);
		expect(html).toContain("Ship items");
		expect(path).toBe(PATH);
	});

	it("puts the bar at the top of the first tab of a tabbed form", async () => {
		const prependTo = vi.fn();
		const $ = vi.fn(() => {
			const section = { on: () => section, prependTo };
			return section;
		});
		const { hub_erp } = runDeskScript(["form_section.js", "case_path.js"], {
			globals: { $ },
			frappe: { xcall: vi.fn().mockResolvedValue(PATH) },
		});
		const frm = form({ name: "SAL-ORD-1" }, [{ wrapper: "details tab" }, { wrapper: "connections tab" }]);
		await hub_erp.service.show_case_path(frm);
		expect(frm.dashboard.add_section).not.toHaveBeenCalled();
		expect(prependTo).toHaveBeenCalledWith("details tab");
		expect($.mock.calls[0][0]).toContain("hub-case-path-holder");
	});

	it("shows no bar for a record in no case, and takes the old one off", async () => {
		const remove = vi.fn();
		const frm = form();
		frm.layout.wrapper.find = vi.fn(() => ({ remove }));
		expect(await load({ xcall: vi.fn().mockResolvedValue(null) }).show_case_path(frm)).toBeUndefined();
		expect(remove).toHaveBeenCalled();
		expect(frm.dashboard.add_section).not.toHaveBeenCalled();
	});

	it("asks for nothing on a form that is not saved", async () => {
		const xcall = vi.fn();
		const frm = { ...form(), is_new: () => true };
		await load({ xcall }).show_case_path(frm);
		expect(xcall).not.toHaveBeenCalled();
	});

	it("drops an answer for a record the form has moved away from", async () => {
		const frm = form();
		const answer = load({ xcall: vi.fn().mockResolvedValue(PATH) }).show_case_path(frm);
		frm.doc.name = "ISS-2";
		expect(await answer).toBeUndefined();
		expect(frm.dashboard.add_section).not.toHaveBeenCalled();
	});

	it("shows nothing when the call fails", async () => {
		const frm = form();
		await expect(load({ xcall: vi.fn().mockRejectedValue(new Error("no")) }).show_case_path(frm)).resolves.toBeUndefined();
		expect(frm.dashboard.add_section).not.toHaveBeenCalled();
	});
});
