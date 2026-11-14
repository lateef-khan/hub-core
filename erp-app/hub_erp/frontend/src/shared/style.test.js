// License: MIT
import postcss from "postcss";
import { readFileSync } from "node:fs";
import { beforeAll, describe, expect, it } from "vitest";

import postcssConfig from "../../postcss.config.js";
import { SCOPE } from "./mount.js";

// The stylesheet every page gets: src/shared/style.css through the build's own PostCSS plugins and tailwind.config.js. A page's
// stylesheet stays loaded in Desk after the page is left, so a rule of it that reaches an element outside `.hub-ui` restyles
// that element in every Desk form and dialog.
let rules;

beforeAll(async () => {
	const from = "src/shared/style.css";
	const { root } = await postcss(postcssConfig.plugins).process(readFileSync(from, "utf8"), { from });

	rules = [];
	root.walkRules((rule) => {
		if (rule.parent.type === "atrule" && /keyframes$/.test(rule.parent.name)) return;

		// Not a restyle: a custom property is read only by what asks for it.
		const styles = rule.nodes.filter((node) => node.type === "decl" && !node.prop.startsWith("--"));
		for (const selector of rule.selectors) rules.push({ selector, props: styles.map((node) => node.prop) });
	});
});

// What a rule's selector reaches: the element itself, for a selector that ends in a pseudo-element (`input::placeholder`).
const reaches = (element, selector) => element.matches(selector.replace(/::[\w-]+$/, "") || "*");
const propsOf = (element) => rules.filter(({ selector }) => reaches(element, selector)).flatMap(({ props }) => props);

function mountInto(html) {
	document.body.innerHTML = html;
	return (id) => document.getElementById(id);
}

describe("the pages' stylesheet", () => {
	it("does not restyle a Desk control: its select, input, textarea or checkbox", () => {
		const get = mountInto(`
			<div class="frappe-control">
				<select id="select"></select><input id="text" type="text"><textarea id="area"></textarea><input id="check" type="checkbox">
			</div>`);

		for (const id of ["select", "text", "area", "check"]) expect(propsOf(get(id))).toEqual([]);
	});

	it("still gives frappe-ui's arrow to a select inside a page", () => {
		const get = mountInto(`<div class="${SCOPE}"><select id="select"></select></div>`);

		expect(propsOf(get("select"))).toContain("background-image");
	});

	it("keeps the dark checkmark for a checkbox inside a page, and gives none to a Desk checkbox", () => {
		document.documentElement.dataset.theme = "dark";
		const get = mountInto(`<input id="desk" type="checkbox" checked><div class="${SCOPE}"><input id="page" type="checkbox" checked></div>`);

		expect(propsOf(get("desk"))).toEqual([]);
		expect(propsOf(get("page"))).toContain("background-image");

		delete document.documentElement.dataset.theme;
	});

	// Bootstrap, on the website and in Desk, gives every label a bottom margin of .5rem, which lifts a checkbox's text above the box.
	it("takes the bottom margin off a label inside a page, and leaves a Desk label alone", () => {
		const get = mountInto(`<label id="desk"></label><div class="${SCOPE}"><label id="page"></label></div>`);

		expect(propsOf(get("desk"))).toEqual([]);
		expect(propsOf(get("page"))).toContain("margin-bottom");
	});
});
