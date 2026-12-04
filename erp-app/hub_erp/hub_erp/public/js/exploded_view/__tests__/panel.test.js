import { describe, expect, it } from "vitest";
import { priceText, quantityText, stockStatus } from "../panel.js";

describe("stockStatus", () => {
	it("is in stock when some stock is free", () => {
		expect(stockStatus({ actual: 8, reserved: 2, available: 6 })).toEqual({ kind: "in", quantity: 6 });
	});

	it("says all is promised when there is stock but none free", () => {
		expect(stockStatus({ actual: 3, reserved: 3, available: 0 })).toEqual({ kind: "reserved", quantity: 0 });
	});

	it("is out of stock with none on hand", () => {
		expect(stockStatus({ actual: 0, reserved: 0, available: 0 }).kind).toBe("out");
	});

	it("is unknown when the ERP gave no answer for the part", () => {
		expect(stockStatus(undefined).kind).toBe("unknown");
	});
});

describe("priceText", () => {
	it("writes the price in its currency", () => {
		expect(priceText({ price: 92.5, currency: "USD" }, "en-US")).toBe("$92.50");
	});

	it("is empty for a part with no price", () => {
		expect(priceText({ price: null, currency: null }, "en-US")).toBe("");
		expect(priceText(undefined, "en-US")).toBe("");
	});

	it("writes a price of 0, which is a price", () => {
		expect(priceText({ price: 0, currency: "USD" }, "en-US")).toBe("$0.00");
	});
});

describe("quantityText", () => {
	it("drops trailing zeros", () => {
		expect(quantityText(8, "en-US")).toBe("8");
		expect(quantityText(2.5, "en-US")).toBe("2.5");
	});
});
