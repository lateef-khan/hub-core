import { afterEach, describe, expect, it } from "vitest";
import { bomField, showBomChoices, shapeChoices } from "../bom_choice.js";

const escape = (text) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;");

describe("shapeChoices", () => {
	it("makes the first line of a BOM's description the title and the second line the subtitle", () => {
		const shaped = shapeChoices(
			[{ value: "BOM-F63-002", description: "F63 Sole F63\nBOM-F63-002 · v002 · 2026-10-15 · Default" }],
			escape
		);
		expect(shaped).toEqual([
			{
				value: "BOM-F63-002",
				description: "",
				html: '<strong>F63 Sole F63</strong><br><span class="small">BOM-F63-002 · v002 · 2026-10-15 · Default</span>',
			},
		]);
	});

	it("escapes the item name, which a person typed", () => {
		const [shaped] = shapeChoices([{ value: "BOM-1", description: "A<b> & C\nBOM-1" }], escape);
		expect(shaped.html).toBe('<strong>A&lt;b> &amp; C</strong><br><span class="small">BOM-1</span>');
	});

	it("leaves a row that is not a BOM (a hint or an action row of the list) as it is", () => {
		const row = { value: "create_new__link_option", html: "<span>Create a new BOM</span>" };
		expect(shapeChoices([row], escape)).toEqual([row]);
	});
});

describe("showBomChoices", () => {
	it("shapes what the field's list reads from the server", () => {
		const plain = [{ value: "BOM-1", description: "F1 Bolt\nBOM-1" }];
		const field = { merge_duplicates: (results) => results };
		showBomChoices(field, escape);
		expect(field.merge_duplicates(plain)[0].html).toBe('<strong>F1 Bolt</strong><br><span class="small">BOM-1</span>');
	});
});

describe("bomField", () => {
	afterEach(() => delete globalThis.__);

	it("is a Link on BOM whose list is the BOM search, labelled by the translation row with the context Item Explorer", () => {
		globalThis.__ = (text, _replace, context) => (text === "BOM" && context === "Item Explorer" ? "Part List" : text);
		const change = () => {};

		const field = bomField(change);

		expect(field).toMatchObject({ fieldname: "bom", label: "Part List", fieldtype: "Link", options: "BOM", change });
		expect(field.get_query()).toEqual({ query: "hub_erp.item_explorer.api.search_boms" });
	});
});
