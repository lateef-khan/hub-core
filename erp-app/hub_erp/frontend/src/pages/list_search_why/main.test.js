import { flushPromises } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";

// main.js puts `mount` on `window.hub_erp.list_search_why`, as the list page finds it.
import "./main.js";

const { mount } = window.hub_erp.list_search_why;
const formLink = (doctype, name) => `/desk/${doctype.toLowerCase().replace(/ /g, "-")}/${encodeURIComponent(name)}`;

// The texts of a line in order. The line spaces its pieces with a gap, not with spaces.
function pieces(element) {
	const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
	const found = [];
	while (walker.nextNode()) if (walker.currentNode.textContent.trim()) found.push(walker.currentNode.textContent.trim());
	return found;
}

afterEach(() => {
	document.body.innerHTML = "";
});

// A list of two found rows, each with the empty line the list page puts under it, and the hidden element of the app.
function list() {
	document.body.innerHTML = `<div class="frappe-list">
		<div class="list-row-container"><div class="list-row"><a>Dana Whitfield</a></div><div class="why hub-ui"></div></div>
		<div class="list-row-container"><div class="list-row"><a>Northside Dealer</a></div><div class="why hub-ui"></div></div>
		<div class="app"></div>
	</div>`;
	const [dana, northside] = document.querySelectorAll(".why");
	return { dana, northside, host: document.querySelector(".app") };
}

describe("the line of what found each row", () => {
	it("says under each row the value that matched, or the document that points at it as a link to its form, and how many more", async () => {
		const { dana, northside, host } = list();
		mount(
			host,
			[
				{
					target: dana,
					reasons: [
						{ value: "Dana Whitfield" },
						{ doctype: "Sales Order", name: "SO-0001" },
						{ doctype: "Serial No", name: "5858101111011768" },
						{ doctype: "Issue", name: "CS-308464" },
					],
				},
				{ target: northside, reasons: [{ doctype: "Serial No", name: "5858101111011768" }] },
			],
			{ formLink },
		);
		await flushPromises();

		expect(pieces(dana)).toEqual(["Matched", "Dana Whitfield", "via", "Sales Order", "SO-0001", "+2 more"]);
		expect(pieces(northside)).toEqual(["via", "Serial No", "5858101111011768"]);
		expect(northside.querySelector("a").getAttribute("href")).toBe("/desk/serial-no/5858101111011768");
	});

	it("takes every line out of the list once destroyed", async () => {
		const { dana, host } = list();
		const app = mount(host, [{ target: dana, reasons: [{ value: "Dana Whitfield" }] }], { formLink });
		await flushPromises();

		app.destroy();
		expect(dana.textContent).toBe("");
	});
});
