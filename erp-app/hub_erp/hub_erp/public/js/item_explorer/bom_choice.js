// License: MIT
// The BOM box of the page and of the item picker (`bomField`), and the choices of a BOM box (the page's BOM and Compare with,
// and the picker's BOM): the item code and name as the title of each choice and the BOM number as its subtitle. The server
// sends the two as the lines of one description (`boms.label`); Desk's Link box shows the BOM name as the title and the
// description under it, so the title is changed here, in the list the box is about to show.

// The BOM box of the page and of the item picker, written once so the two stay the same. `translate` is Desk's `__`: a company
// app renames the box with one row in its translations file, `BOM,Part List,Item Explorer`. The list searches by item code,
// item name, BOM number or the day it was made. `change` is what the box calls when its value changes.
export function bomField(translate, change) {
	return {
		fieldname: "bom",
		label: translate("BOM", null, "Item Explorer"),
		fieldtype: "Link",
		options: "BOM",
		get_query: () => ({ query: "hub_erp.item_explorer.api.search_boms" }),
		change,
	};
}

// A description with a second line becomes a title over a subtitle. The text is a person's, so it is escaped.
export function shapeChoices(results, escape) {
	return results.map((result) => {
		const [title, subtitle] = (result.description || "").split("\n");
		if (subtitle === undefined) return result;
		return { ...result, description: "", html: `<strong>${escape(title)}</strong><br><span class="small">${escape(subtitle)}</span>` };
	});
}

// `field`: a Link control. Its `merge_duplicates` is the step between the server's answer and the list it shows.
export function showBomChoices(field, escape) {
	const merge = field.merge_duplicates.bind(field);
	field.merge_duplicates = (results) => shapeChoices(merge(results), escape);
}
