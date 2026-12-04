import { describe, expect, it } from "vitest";
import { runDeskScript } from "./desk_script.js";

const indicatorOf = (name, doctype, erpnext) => {
	const frappe = { listview_settings: erpnext ? { [doctype]: { ...erpnext } } : {} };
	const loaded = runDeskScript(name, { frappe });
	return loaded.frappe.listview_settings[doctype];
};

describe("a Warranty Claim's title", () => {
	const settings = () => indicatorOf("warranty_claim_list.js", "Warranty Claim");
	const title = (status, workflow_state) => settings().get_indicator({ status, workflow_state }).slice(0, 2);

	it("says Proposed while a draft waits for a person", () => {
		expect(title("Open", "Proposed")).toEqual(["Proposed", "orange"]);
	});

	it("never says Proposed once the claim has moved on", () => {
		expect(title("Closed", "Proposed")).toEqual(["Closed", "green"]);
		expect(title("Work In Progress", "Proposed")).toEqual(["Work In Progress", "blue"]);
		expect(title("Cancelled", "Proposed")).toEqual(["Cancelled", "red"]);
	});

	it("shows the real status of an accepted claim, not the state's name", () => {
		expect(title("Open", "Open")).toEqual(["Open", "orange"]);
		expect(title("Closed", "Open")).toEqual(["Closed", "green"]);
	});

	it("filters the list by what it shows", () => {
		expect(settings().get_indicator({ status: "Closed", workflow_state: "Proposed" })[2]).toBe("status,=,Closed");
		expect(settings().get_indicator({ status: "Open", workflow_state: "Proposed" })[2]).toBe(
			"workflow_state,=,Proposed|status,=,Open"
		);
	});

	it("asks the list for the two fields it reads", () => {
		expect(settings().add_fields).toEqual(["status", "workflow_state"]);
	});
});

describe("a Task's title", () => {
	const erpnext = {
		add_fields: ["project"],
		get_indicator: (doc) => [doc.status, { Completed: "green", Working: "orange" }[doc.status], "status,=," + doc.status],
	};
	const settings = () => indicatorOf("task_list.js", "Task", erpnext);

	it("says Proposed while a draft waits for a person", () => {
		expect(settings().get_indicator({ status: "Open", workflow_state: "Proposed" }).slice(0, 2)).toEqual([
			"Proposed",
			"orange",
		]);
	});

	it("keeps the ERP's own title for a visit that has moved on", () => {
		expect(settings().get_indicator({ status: "Completed", workflow_state: "Proposed" })).toEqual([
			"Completed",
			"green",
			"status,=,Completed",
		]);
		expect(settings().get_indicator({ status: "Open", workflow_state: "Scheduled" })[0]).toBe("Open");
	});

	it("keeps the ERP's own list fields and adds its two", () => {
		expect(settings().add_fields).toEqual(["project", "status", "workflow_state"]);
	});
});
