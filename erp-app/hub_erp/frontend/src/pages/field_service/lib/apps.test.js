import { describe, expect, it } from "vitest";

import { appRows } from "./apps.js";

const desk = { title: "ERP", logo: "/erp.svg", route: "/desk" };

describe("the Apps submenu", () => {
	it("has the staff screen first, then the other apps in the order Frappe gives them", () => {
		const rows = appRows(desk, [
			{ name: "crm", title: "CRM", logo: "/crm.svg", route: "/crm" },
			{ name: "web_shop", title: "Web Shop", logo: "/shop.svg", route: "/all-products" },
		]);

		expect(rows.map((row) => row.title)).toEqual(["ERP", "CRM", "Web Shop"]);
		expect(rows[0].route).toBe("/desk");
	});

	it("leaves out Field Service itself, and the second ERP row", () => {
		const rows = appRows(desk, [
			{ name: "erpnext", title: "ERP", logo: "/erp.svg", route: "/desk/home" },
			{ name: "field_service", title: "Field Service", logo: "/fs.svg", route: "/field-service" },
			{ name: "crm", title: "CRM", logo: "/crm.svg", route: "/crm" },
		]);

		expect(rows.map((row) => row.title)).toEqual(["ERP", "CRM"]);
	});

	it("is just the staff screen when the call gave nothing", () => {
		expect(appRows(desk, null)).toEqual([desk]);
	});
});
