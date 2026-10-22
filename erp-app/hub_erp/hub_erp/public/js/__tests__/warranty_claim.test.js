import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

// The billing summary (hub_erp.service.billing) never answers here, so only the visit button is added.
function refreshed(doc, frappe = {}) {
	const service = { show_coverage: vi.fn().mockResolvedValue(undefined) };
	const { form_handlers } = runDeskScript("warranty_claim.js", {
		globals: { hub_erp: { service } },
		frappe: { xcall: vi.fn(() => new Promise(() => {})), ...frappe },
	});
	const frm = {
		doc,
		fields_dict: {},
		is_new: () => false,
		is_dirty: () => false,
		set_df_property: vi.fn(),
		add_custom_button: vi.fn(),
	};
	form_handlers["Warranty Claim"].refresh(frm);
	return frm;
}

describe("the visit button of a Warranty Claim", () => {
	it("is named Service visit, under Create, for a claim that is still open", () => {
		const frm = refreshed({ status: "Open", serial_no: "SN-1" });
		expect(frm.add_custom_button).toHaveBeenCalledOnce();
		const [label, , group] = frm.add_custom_button.mock.calls[0];
		expect([label, group]).toEqual(["Service visit", "Create"]);
	});

	it.each(["Closed", "Cancelled"])("is not offered for a %s claim", (status) => {
		expect(refreshed({ status, serial_no: "SN-1" }).add_custom_button).not.toHaveBeenCalled();
	});

	it("opens the visit that the server makes from this claim", () => {
		const open_mapped_doc = vi.fn();
		const frm = refreshed({ status: "Open" }, { model: { open_mapped_doc } });
		frm.add_custom_button.mock.calls[0][1]();
		expect(open_mapped_doc).toHaveBeenCalledWith({ method: "hub_erp.service.visits.make_task", frm });
	});
});
