// License: MIT
// The Item Explorer's part of the boxes under the column headings (the boxes themselves: explorer_grid/column_filters.js).

import { cleanTexts } from "../explorer_grid/column_filters.js";

// The columns the server filters the plain list of Items by (`items.TEXT_COLUMNS`). The text under any other column is
// a BOM Item field: it needs a BOM.
const ITEM_COLUMNS = new Set(["item_code", "item_name"]);

// The headings of the BOM Item fields with text under them. With no BOM chosen those texts match nothing.
export function lineOnlyLabels(texts, columns) {
	const labels = [];
	for (const column of columns) {
		if (column.filterable && !ITEM_COLUMNS.has(column.id) && cleanTexts(texts)[column.id]) labels.push(column.header);
	}
	return labels;
}
