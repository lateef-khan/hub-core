// License: MIT
// The Contractor Explorer's columns and the cache keys of its calls. No Vue here, so it can be tested without a browser.

import { cleanTexts } from "../explorer_grid/column_filters.js";
import { sortArgs } from "../explorer_grid/sorting.js";

export const ROOT = "contractor-explorer";

const NUMBER_TYPES = new Set(["Float", "Int", "Currency", "Percent"]);

// `{id, header, size, numeric, sortable, filterable, fieldtype, options}` for each column of `get_columns`.
export function toColumns(serverColumns) {
	return serverColumns.map((column) => ({
		id: column.fieldname,
		header: column.label,
		size: column.width || 120,
		numeric: NUMBER_TYPES.has(column.fieldtype),
		sortable: !!column.sortable,
		filterable: !!column.filterable,
		fieldtype: column.fieldtype,
		options: column.options || "",
	}));
}

// The filters that change what a call answers, with the blank ones left out, so no postal code and an empty one are
// the same question. `columns` is the text under the column headings.
export function cleanFilters(filters) {
	const clean = {};
	for (const [name, value] of Object.entries(filters || {})) {
		if (name === "columns") {
			const texts = cleanTexts(value);
			if (Object.keys(texts).length) clean.columns = texts;
			continue;
		}
		const trimmed = typeof value === "string" ? value.trim() : value;
		if (trimmed === "" || trimmed === null || trimmed === undefined || trimmed === 0 || trimmed === "0" || trimmed === false) continue;
		clean[name] = trimmed;
	}
	return clean;
}

// One list: the filters, the sort and the page size.
export function pageKey(filters, sorting, pageSize) {
	return [ROOT, cleanFilters(filters), sortArgs(sorting), pageSize];
}
