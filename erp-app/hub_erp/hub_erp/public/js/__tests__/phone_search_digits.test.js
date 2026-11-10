import { describe, expect, it } from "vitest";
import { runDeskScript } from "./desk_script.js";

const digits_of = runDeskScript("phone_search_digits.js").hub_erp.service.phone_search_digits;

// Expected values: the examples of service/desk/search.py (`digits_of`: "+1 512 555 0142" is "15125550142 5125550142",
// "(512) 555-0142" is "5125550142") and Chatwoot's E.164 rule (a "+", then at most 15 digits, no spaces).
describe("phone_search_digits", () => {
	it("keeps the last ten digits of an E.164 number, the form that phone_digits holds for every stored number", () => {
		expect(digits_of("+15125550142")).toBe("5125550142");
		expect(digits_of("+447911123456")).toBe("7911123456");
	});

	it("gives the same ten digits however the number is typed", () => {
		expect(digits_of("+1 512 555 0142")).toBe("5125550142");
		expect(digits_of("(512) 555-0142")).toBe("5125550142");
		expect(digits_of("5125550142")).toBe("5125550142");
	});

	it("keeps a shorter number whole", () => {
		expect(digits_of("555-0142")).toBe("5550142");
		expect(digits_of("1234")).toBe("1234");
	});

	it("gives nothing for no number or fewer than four digits, so the list stays as it is", () => {
		for (const phone of [undefined, null, "", "  ", "+", "123", "ext"]) expect(digits_of(phone)).toBe("");
	});
});
