import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

function refreshed(items) {
	const service = { show_case_path: vi.fn() };
	const { form_handlers } = runDeskScript("delivery_note.js", { globals: { hub_erp: { service } } });
	const frm = { doc: { items } };
	form_handlers["Delivery Note"].refresh(frm);
	return { frm, service };
}

describe("the Delivery Note of a Warranty Claim's part", () => {
	it("shows the case path bar", () => {
		const { frm, service } = refreshed([{ item_code: "BELT", warranty_claim_part: "abc123" }]);
		expect(service.show_case_path).toHaveBeenCalledWith(frm);
	});

	it("is left as ERPNext has it when no line came from a claim", () => {
		expect(refreshed([{ item_code: "BELT", warranty_claim_part: null }]).service.show_case_path).not.toHaveBeenCalled();
		expect(refreshed([]).service.show_case_path).not.toHaveBeenCalled();
	});
});
