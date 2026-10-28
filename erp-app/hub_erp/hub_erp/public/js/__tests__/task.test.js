import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

function refreshed(doc) {
	const service = { show_case_path: vi.fn() };
	const { form_handlers } = runDeskScript("task.js", {
		globals: { hub_erp: { service } },
		frappe: { xcall: vi.fn() },
	});
	const frm = { doc, add_custom_button: vi.fn() };
	form_handlers.Task.refresh(frm);
	return { frm, service };
}

describe("the visit of a Warranty Claim", () => {
	it("shows the case path bar and has Book visit", () => {
		const { frm, service } = refreshed({ name: "TASK-1", status: "Open", warranty_claim: "SER-WRN-1" });
		expect(service.show_case_path).toHaveBeenCalledWith(frm);
		expect(frm.add_custom_button.mock.calls.map(([label]) => label)).toEqual(["Book visit"]);
	});

	it("has Book visit on an unsaved visit of an Issue whose claim is made when it is saved", () => {
		const { frm } = refreshed({ name: "new-task-1", status: "Open", make_claim: 1 });
		expect(frm.add_custom_button.mock.calls.map(([label]) => label)).toEqual(["Book visit"]);
	});

	it("shows no bar for a visit of a Maintenance Schedule row, which is in no claim's case", () => {
		const { service } = refreshed({ name: "TASK-2", status: "Open", maintenance_schedule_detail: "ROW-1" });
		expect(service.show_case_path).not.toHaveBeenCalled();
	});

	it("shows the bar of a finished visit, which has no Book visit", () => {
		const { frm, service } = refreshed({ name: "TASK-1", status: "Completed", warranty_claim: "SER-WRN-1" });
		expect(service.show_case_path).toHaveBeenCalledOnce();
		expect(frm.add_custom_button).not.toHaveBeenCalled();
	});
});
