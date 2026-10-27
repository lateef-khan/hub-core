import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

const form = (tabs) => ({
	dashboard: { add_section: vi.fn() },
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
		expect($.mock.calls[0][0]).toContain('class="form-section card-section visible-section my-holder"');
		// Desk hides a section of a tab that holds no control.
		expect($.mock.calls[0][0]).toContain('class="section-body frappe-control"');
	});
});
