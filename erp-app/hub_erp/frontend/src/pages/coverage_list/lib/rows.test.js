import { describe, expect, it } from "vitest";
import { coverageRows } from "./rows.js";

const t = (text) => text;
// Desk writes a user's date as MM-DD-YYYY by default.
const formatDate = (iso) => iso.split("-").slice(1).concat(iso.split("-")[0]).join("-");

describe("coverageRows", () => {
	it("gives a covered component its day and a green Covered badge", () => {
		expect(coverageRows([{ component: "Parts", covered_until: "2036-10-17", covered: 1, lifetime: 0 }], t, formatDate)).toEqual([
			{ component: "Parts", until: "10-17-2036", ended: false, badge: { theme: "green", label: "Covered" } },
		]);
	});

	it("says Lifetime, with a blue badge, for a component covered for life", () => {
		expect(coverageRows([{ component: "Motor", covered_until: null, covered: 1, lifetime: 1 }], t, formatDate)).toEqual([
			{ component: "Motor", until: "Lifetime", ended: false, badge: { theme: "blue", label: "Lifetime" } },
		]);
	});

	it("marks an ended component, with the day it ended and a grey Ended badge", () => {
		expect(coverageRows([{ component: "Cosmetic / wear", covered_until: "2027-04-20", covered: 0, lifetime: 0 }], t, formatDate)).toEqual([
			{ component: "Cosmetic / wear", until: "04-20-2027", ended: true, badge: { theme: "gray", label: "Ended" } },
		]);
	});

	it("leaves the day empty for a component that was never covered", () => {
		expect(coverageRows([{ component: "Labor", covered_until: null, covered: 0, lifetime: 0 }], t, formatDate)[0].until).toBe("");
	});
});
