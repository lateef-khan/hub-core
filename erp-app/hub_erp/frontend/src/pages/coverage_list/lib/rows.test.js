import { describe, expect, it } from "vitest";
import { coverageRows } from "./rows.js";

const t = (text) => text;
// Desk writes a user's date as MM-DD-YYYY by default, and a number with a comma between thousands.
const formatDate = (iso) => iso.split("-").slice(1).concat(iso.split("-")[0]).join("-");
const formatNumber = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
const rowsOf = (rows) => coverageRows(rows, t, formatDate, formatNumber);

describe("coverageRows", () => {
	it("gives a covered component its day, its days left with a thousands separator, and a green Covered badge", () => {
		expect(rowsOf([{ component: "Parts", covered_until: "2036-10-17", covered: 1, lifetime: 0, days_left: 1091 }])).toEqual([
			{ component: "Parts", until: "10-17-2036", daysLeft: "1,091", ended: false, badge: { theme: "green", label: "Covered" } },
		]);
	});

	it("shows 1 day left on the last covered day", () => {
		expect(rowsOf([{ component: "Parts", covered_until: "2026-10-20", covered: 1, lifetime: 0, days_left: 1 }])[0].daysLeft).toBe("1");
	});

	it("says Lifetime, with a blue badge, for a component covered for life, and leaves its days left empty", () => {
		expect(rowsOf([{ component: "Motor", covered_until: null, covered: 1, lifetime: 1, days_left: null }])).toEqual([
			{ component: "Motor", until: "Lifetime", daysLeft: "", ended: false, badge: { theme: "blue", label: "Lifetime" } },
		]);
	});

	it("marks an ended component, with the day it ended, a dash for days left and a grey Ended badge", () => {
		expect(rowsOf([{ component: "Cosmetic / wear", covered_until: "2027-04-20", covered: 0, lifetime: 0, days_left: null }])).toEqual([
			{ component: "Cosmetic / wear", until: "04-20-2027", daysLeft: "–", ended: true, badge: { theme: "gray", label: "Ended" } },
		]);
	});

	it("leaves the day empty for a component that was never covered", () => {
		expect(rowsOf([{ component: "Labor", covered_until: null, covered: 0, lifetime: 0, days_left: null }])[0].until).toBe("");
	});
});
