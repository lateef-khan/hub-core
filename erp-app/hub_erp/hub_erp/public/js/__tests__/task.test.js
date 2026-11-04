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

describe("Book visit", () => {
	function booking(booked) {
		const alerts = [];
		const pick = vi.fn(async ({ onPick }) => onPick({ supplier: "Acme Repair" }, { hide: vi.fn(), get_value: (name) => (name === "hours" ? 2.5 : undefined) }));
		const xcall = vi.fn(async (method) => (method.endsWith("book_visit") ? booked : {}));
		const { frappe, hub_erp } = runDeskScript("task.js", {
			globals: { __: (text, args = []) => text.replace(/\{(\d+)\}/g, (_match, index) => args[index]), hub_erp: { service: {}, contractor_explorer: { pick } } },
			frappe: { xcall, require: async () => {}, show_alert: (alert) => alerts.push(alert) },
		});
		const frm = { doc: { name: "TASK-1", subject: "Fix belt" }, is_dirty: () => false, is_new: () => false, reload_doc: vi.fn() };
		return { frappe, hub_erp, frm, alerts, xcall };
	}

	it("offers the visit with the hours of the picker, and tells who was offered it and until when, not that the visit is booked", async () => {
		const { hub_erp, frm, alerts, xcall } = booking({ task: "TASK-1", contractor: "Acme Repair", reply_by: "11-05-2026 9:00 AM" });

		await hub_erp.service.book_visit(frm);
		await new Promise((resolve) => setTimeout(resolve));

		expect(xcall).toHaveBeenCalledWith("hub_erp.service.contractors.api.book_visit", { task: "TASK-1", contractor: "Acme Repair", estimate_hours: 2.5 });
		expect(alerts).toEqual([{ message: "The visit is offered to Acme Repair. They answer by 11-05-2026 9:00 AM.", indicator: "green" }]);
		expect(frm.reload_doc).toHaveBeenCalledOnce();
	});
});
