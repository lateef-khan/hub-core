import { describe, expect, it, vi } from "vitest";
import { runDeskScript } from "./desk_script.js";

function refreshed(doc, { can_create_invoice = false } = {}) {
	const service = { show_case_path: vi.fn() };
	const { form_handlers } = runDeskScript("task.js", {
		globals: { hub_erp: { service } },
		frappe: { model: { can_create: (doctype) => doctype === "Purchase Invoice" && can_create_invoice } },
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
		const server = vi.fn(async (method) => (method.endsWith("book_visit") ? booked : {}));
		const { frappe, hub_erp } = runDeskScript("task.js", {
			globals: { __: (text, args = []) => text.replace(/\{(\d+)\}/g, (_match, index) => args[index]), hub_erp: { service: {}, contractor_explorer: { pick } } },
			server,
			frappe: { require: async () => {}, show_alert: (alert) => alerts.push(alert) },
		});
		const frm = { doc: { name: "TASK-1", subject: "Fix belt" }, is_dirty: () => false, is_new: () => false, reload_doc: vi.fn() };
		return { frappe, hub_erp, frm, alerts, server };
	}

	it("offers the visit with the hours of the picker, and tells who was offered it and until when, not that the visit is booked", async () => {
		const { hub_erp, frm, alerts, server } = booking({ task: "TASK-1", contractor: "Acme Repair", reply_by: "11-05-2026 9:00 AM" });

		await hub_erp.service.book_visit(frm);
		await new Promise((resolve) => setTimeout(resolve));

		expect(server).toHaveBeenCalledWith("hub_erp.service.contractors.api.book_visit", { task: "TASK-1", contractor: "Acme Repair", estimate_hours: 2.5 });
		expect(alerts).toEqual([{ message: "The visit is offered to Acme Repair. They answer by 11-05-2026 9:00 AM.", indicator: "green" }]);
		expect(frm.reload_doc).toHaveBeenCalledOnce();
	});
});

describe("the review of a contractor's finished job", () => {
	const visit = { name: "TASK-1", warranty_claim: "SER-WRN-1", contractor: "Acme Repair", contractor_hours: 1.5 };
	const labels = (frm) => frm.add_custom_button.mock.calls.map(([label]) => label);

	it("has Approve result and Send back, and no Book visit, while the job waits for review", () => {
		const { frm } = refreshed({ ...visit, status: "Pending Review" });
		expect(labels(frm)).toEqual(["Approve result", "Send back"]);
	});

	it("reviews a job that the ERP turned Overdue while it waited, but not an ordinary late job", () => {
		const waiting = refreshed({ ...visit, status: "Overdue", review_date: "2026-11-05" });
		const late = refreshed({ ...visit, status: "Overdue" });
		expect(labels(waiting.frm)).toEqual(["Approve result", "Send back"]);
		expect(labels(late.frm)).toEqual(["Book visit"]);
	});

	it("has Undo approval on a Completed contractor job, and nothing on a Completed job with no contractor", () => {
		const approved = refreshed({ ...visit, status: "Completed" });
		const staff = refreshed({ ...visit, status: "Completed", contractor: undefined });
		expect(labels(approved.frm)).toEqual(["Undo approval"]);
		expect(labels(staff.frm)).toEqual([]);
	});

	function reviewing(doc = { ...visit, status: "Pending Review" }) {
		const alerts = [];
		const reviewed = { status: "Completed" };
		const server = vi.fn(async () => reviewed);
		const prompts = [];
		const { hub_erp } = runDeskScript("task.js", {
			globals: { hub_erp: { service: {} } },
			server,
			frappe: {
				show_alert: (alert) => alerts.push(alert),
				prompt: (fields, onSubmit) => prompts.push({ fields, onSubmit }),
				confirm: (_message, onYes) => onYes(),
			},
		});
		const frm = { doc, is_dirty: () => false, is_new: () => false, reload_doc: vi.fn() };
		return { hub_erp, frm, alerts, server, prompts };
	}

	it("approves with the hours the office typed, starting from the hours the contractor wrote", async () => {
		const { hub_erp, frm, alerts, server, prompts } = reviewing();

		await hub_erp.service.approve_result(frm);
		expect(prompts[0].fields.default).toBe(1.5);
		await prompts[0].onSubmit({ hours: 2.25 });

		expect(server).toHaveBeenCalledWith("hub_erp.service.contractors.review.approve_result", { task: "TASK-1", hours: 2.25 });
		expect(frm.reload_doc).toHaveBeenCalledOnce();
		expect(alerts).toEqual([{ message: "The result is approved.", indicator: "green" }]);
	});

	it("sends back with a note that is needed", async () => {
		const { hub_erp, frm, server, prompts } = reviewing();

		await hub_erp.service.send_back_result(frm);
		expect(prompts[0].fields.reqd).toBe(1);
		await prompts[0].onSubmit({ note: "The belt photo is blurry." });

		expect(server).toHaveBeenCalledWith("hub_erp.service.contractors.review.send_back_result", { task: "TASK-1", note: "The belt photo is blurry." });
		expect(frm.reload_doc).toHaveBeenCalledOnce();
	});

	it("undoes an approval after the person confirms", async () => {
		const { hub_erp, frm, server } = reviewing({ ...visit, status: "Completed" });

		await hub_erp.service.undo_approval(frm);

		expect(server).toHaveBeenCalledWith("hub_erp.service.contractors.review.undo_approval", { task: "TASK-1" });
		expect(frm.reload_doc).toHaveBeenCalledOnce();
	});
});

describe("Make Purchase Invoice", () => {
	const approved = { name: "TASK-1", warranty_claim: "SER-WRN-1", contractor: "Acme Repair", status: "Completed" };
	const labels = (frm) => frm.add_custom_button.mock.calls.map(([label]) => label);

	it("is on an approved contractor job for a person who may create a Purchase Invoice, beside Undo approval", () => {
		const { frm } = refreshed(approved, { can_create_invoice: true });
		expect(labels(frm)).toEqual(["Make Purchase Invoice", "Undo approval"]);
	});

	it("is not shown to a person who may not create a Purchase Invoice", () => {
		const { frm } = refreshed(approved);
		expect(labels(frm)).toEqual(["Undo approval"]);
	});

	it("is not shown while the job waits for review", () => {
		const { frm } = refreshed({ ...approved, status: "Pending Review" }, { can_create_invoice: true });
		expect(labels(frm)).toEqual(["Approve result", "Send back"]);
	});

	function making(made) {
		const alerts = [];
		const set_route = vi.fn();
		const server = vi.fn(async () => ({ purchase_invoice: "ACC-PINV-1", made }));
		const { hub_erp } = runDeskScript("task.js", {
			globals: { hub_erp: { service: {} } },
			server,
			frappe: { set_route, show_alert: (alert) => alerts.push(alert) },
		});
		const frm = { doc: approved, is_dirty: () => false, is_new: () => false };
		return { hub_erp, frm, alerts, set_route, server };
	}

	it("makes the draft from the job and opens it", async () => {
		const { hub_erp, frm, alerts, set_route, server } = making(true);

		await hub_erp.service.make_purchase_invoice(frm);

		expect(server).toHaveBeenCalledWith("hub_erp.service.contractors.purchase_invoice.make_purchase_invoice", { task: "TASK-1" });
		expect(set_route).toHaveBeenCalledWith("Form", "Purchase Invoice", "ACC-PINV-1");
		expect(alerts).toEqual([{ message: "A draft Purchase Invoice is made. Check it, then submit it.", indicator: "green" }]);
	});

	it("opens the invoice the job has already, and says nothing new was made", async () => {
		const { hub_erp, frm, alerts, set_route } = making(false);

		await hub_erp.service.make_purchase_invoice(frm);

		expect(set_route).toHaveBeenCalledWith("Form", "Purchase Invoice", "ACC-PINV-1");
		expect(alerts).toEqual([]);
	});
});
