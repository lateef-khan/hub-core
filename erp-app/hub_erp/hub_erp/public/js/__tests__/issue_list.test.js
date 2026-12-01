import { describe, expect, it } from "vitest";
import { runDeskScript } from "./desk_script.js";

async function configsOf(erpnext_configs) {
	const { frappe } = runDeskScript("issue_list.js", {
		frappe: { listview_settings: erpnext_configs ? { Issue: { custom_filter_configs: erpnext_configs } } : {} },
	});

	return frappe.listview_settings["Issue"].custom_filter_configs();
}

describe("the Issue Type filter of the Issue list", () => {
	it("filters on the Issue Type of the case's rows, so a case with two types shows under either", async () => {
		expect(await configsOf()).toEqual([
			{
				fieldtype: "Link",
				label: "Issue Type",
				options: "Issue Type",
				fieldname: "issue_type",
				doctype: "Case Issue Type",
				condition: "=",
			},
		]);
	});

	it("keeps the filters ERPNext's list already has, whether it gave a list or a function", async () => {
		const erpnext = { fieldtype: "Data", fieldname: "subject" };

		expect((await configsOf([erpnext]))[0]).toEqual(erpnext);
		expect((await configsOf(async () => [erpnext]))[0]).toEqual(erpnext);
	});
});
