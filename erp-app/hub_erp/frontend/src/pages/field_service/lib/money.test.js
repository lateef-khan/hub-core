import { describe, expect, it } from "vitest";

import { jobLabel, money, printUrl } from "./money.js";

describe("an amount", () => {
	it("is written in its currency", () => {
		expect(money(145, "USD", "en-US")).toBe("$145.00");
		expect(money(1234.5, "USD", "en-US")).toBe("$1,234.50");
	});

	it("is written plainly when the currency is not known", () => {
		expect(money(145, null, "en-US")).toBe("145");
	});
});

describe("the print view", () => {
	it("is Frappe's /printview of the document, with no format named so the document type's default one prints", () => {
		expect(printUrl("Purchase Invoice", "PINV-00082")).toBe("/printview?doctype=Purchase%20Invoice&name=PINV-00082");
	});
});

describe("a job", () => {
	it("is the customer and the unit", () => {
		expect(jobLabel({ task: "TASK-1", customer_name: "Dana Ortiz", unit: "Treadmill TR-50" })).toBe("Dana Ortiz · Treadmill TR-50");
	});

	it("is the unit and the number when the customer is left out", () => {
		expect(jobLabel({ task: "TASK-1", customer_name: null, unit: "Treadmill TR-50" })).toBe("TASK-1 · Treadmill TR-50");
	});

	it("is a dash when the money has no job", () => {
		expect(jobLabel(null)).toBe("-");
	});
});
