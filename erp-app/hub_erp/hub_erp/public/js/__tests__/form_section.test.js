import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

const form = (tabs) => ({
	dashboard: { add_section: vi.fn(), parent: "dashboard-parent" },
	layout: { tabs, wrapper: { find: vi.fn(() => ({ remove: vi.fn() })) } },
});

describe("place_section", () => {
	it("puts the section in the dashboard of a form with no tabs, named by its CSS class", () => {
		const { hub_erp } = runDeskScript("form_section.js");
		const frm = form([]);
		hub_erp.service.place_section(frm, "my-holder", "My title", "<b>x</b>");
		expect(frm.dashboard.add_section).toHaveBeenCalledWith("<b>x</b>", "My title", "my-holder");
		expect(frm.layout.wrapper.find).toHaveBeenCalledWith(".my-holder");
	});

	it("puts it at the top of the first tab of a tabbed form, whose dashboard is out of sight", () => {
		const prependTo = vi.fn();
		const $ = vi.fn(() => ({ prependTo }));
		const { hub_erp } = runDeskScript("form_section.js", { globals: { $ } });
		const frm = form([{ wrapper: "first" }, { wrapper: "second" }]);
		hub_erp.service.place_section(frm, "my-holder", "My title", "<b>x</b>");
		expect(frm.dashboard.add_section).not.toHaveBeenCalled();
		expect(prependTo).toHaveBeenCalledWith("first");
	});

	it("puts it at the top of the form, above its tabs, when asked, so it shows on every tab", () => {
		const prependTo = vi.fn();
		const $ = vi.fn(() => ({ prependTo }));
		const { hub_erp } = runDeskScript("form_section.js", { globals: { $ } });
		const frm = form([{ wrapper: "first" }, { wrapper: "second" }]);

		hub_erp.service.place_section(frm, "my-holder", "", "<b>x</b>", { above_tabs: true });

		expect(frm.dashboard.add_section).not.toHaveBeenCalled();
		expect(prependTo).toHaveBeenCalledWith(frm.layout.wrapper);
	});

	// The structure Desk builds for a section of a form (frappe/form/section.js and column.js): the head, then the body
	// with one full-width column holding a control. Desk's own CSS spaces the sides and the foot of such a section.
	// A section in a tab with no control in it is hidden by Desk (`refresh_sections`), so the content is a control.
	it("is built as Desk builds a section of a form, with its content as a control in a full-width column", () => {
		const $ = vi.fn(() => ({ prependTo: vi.fn() }));
		const { hub_erp } = runDeskScript("form_section.js", { globals: { $ } });
		hub_erp.service.place_section(form([{ wrapper: "first" }, { wrapper: "second" }]), "my-holder", "My title", "<b>x</b>");
		expect($.mock.calls[0][0]).toBe(
			'<div class="form-section card-section visible-section my-holder">' +
				'<div class="section-head">My title</div>' +
				'<div class="section-body"><div class="form-column col-sm-12"><form>' +
				'<div class="frappe-control form-group"><b>x</b></div></form></div></div></div>'
		);
	});

	it("has no head when it has no title", () => {
		const $ = vi.fn(() => ({ prependTo: vi.fn() }));
		const { hub_erp } = runDeskScript("form_section.js", { globals: { $ } });
		hub_erp.service.place_section(form([{ wrapper: "first" }, { wrapper: "second" }]), "my-holder", "", "<b>x</b>");
		expect($.mock.calls[0][0]).not.toContain("section-head");
	});

	it("goes above the other sections of the dashboard when asked to come first", () => {
		const { hub_erp } = runDeskScript("form_section.js");
		const prependTo = vi.fn();
		const closest = vi.fn(() => ({ prependTo }));
		const frm = form([]);
		frm.dashboard.add_section.mockReturnValue({ closest });
		hub_erp.service.place_section(frm, "my-holder", "", "<b>x</b>", { first: true });
		expect(closest).toHaveBeenCalledWith(".form-dashboard-section");
		expect(prependTo).toHaveBeenCalledWith("dashboard-parent");
	});
});
