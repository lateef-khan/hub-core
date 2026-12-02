import { describe, expect, it } from "vitest";

import { fakeHost, mountWith } from "../../shared/test-support.js";
import App from "./App.vue";

// Desk writes a user's date as MM-DD-YYYY by default.
const formatDate = (iso) => iso.split("-").slice(1).concat(iso.split("-")[0]).join("-");
const formatNumber = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");

// The rows of the design: a covered component, one covered for life, and one that has ended.
const ROWS = [
	{ component: "Parts", covered_until: "2036-10-17", covered: 1, lifetime: 0, days_left: 3651 },
	{ component: "Motor", covered_until: null, covered: 1, lifetime: 1, days_left: null },
	{ component: "Cosmetic / wear", covered_until: "2027-04-20", covered: 0, lifetime: 0, days_left: null },
];

const show = (rows) => mountWith(App, fakeHost({}, { formatDate, formatNumber }), { rows });
const cells = (row) => row.findAll('[role="cell"]').map((cell) => cell.text());

describe("the coverage list", () => {
	it("is a table of Component, Covered until, Days left and Status, a row per component in the server's order", async () => {
		const wrapper = await show(ROWS);

		expect(wrapper.findAll('[role="columnheader"]').map((cell) => cell.text())).toEqual(["Component", "Covered until", "Days left", "Status"]);
		expect(wrapper.findAll('[role="row"]').slice(1).map(cells)).toEqual([
			["Parts", "10-17-2036", "3,651", "Covered"],
			["Motor", "Lifetime", "", "Lifetime"],
			["Cosmetic / wear", "04-20-2027", "–", "Ended"],
		]);
	});

	it("keeps a date on one line, so 11-22-2028 does not break at its dash", async () => {
		const wrapper = await show(ROWS);
		const dates = wrapper.findAll('[role="row"]').slice(1).map((row) => row.findAll('[role="cell"]')[1]);

		expect(dates.map((cell) => cell.classes("whitespace-nowrap"))).toEqual([true, true, true]);
	});

	it("draws an ended row grey", async () => {
		const wrapper = await show(ROWS);
		const rows = wrapper.findAll('[role="row"]').slice(1);

		expect(rows.map((row) => row.findAll('[role="cell"]').every((cell) => cell.classes("text-ink-gray-4")))).toEqual([false, false, true]);
	});

	it("shows a component name as text, not as markup", async () => {
		const wrapper = await show([{ component: "<b>Deck</b>", covered_until: null, covered: 1, lifetime: 1, days_left: null }]);

		expect(wrapper.find('[role="cell"]').text()).toBe("<b>Deck</b>");
	});

	it("draws nothing for a coverage with no components", async () => {
		const wrapper = await show([]);

		expect(wrapper.text()).toBe("");
	});
});
