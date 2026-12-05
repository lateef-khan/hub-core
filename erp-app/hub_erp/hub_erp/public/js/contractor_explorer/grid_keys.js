// License: MIT
// The Contractor Explorer's columns and the cache keys of its calls. No Vue here, so it can be tested without a browser.
// The keys follow the page's one key rule (data/keys.js): the rows are Suppliers, then the method that reads them.

import { keyOf } from "../data/keys.js";
import { cleanTexts } from "../explorer_grid/column_filters.js";
import { sortArgs } from "../explorer_grid/sorting.js";

export const FIND_METHOD = "hub_erp.service.contractors.api.find_contractors";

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
	return keyOf("Supplier", FIND_METHOD, cleanFilters(filters), sortArgs(sorting), pageSize);
}

export const DISTANCE = "distance";

// The order the rows start in: with a place to measure from (a typed Near, else the visit), the nearest first, as someone
// who searches by an address expects; else the server's ranking. `shown` is the ids of the columns on screen.
export function startSorting(filters, shown) {
	const near = String(filters?.near || "").trim();
	return (near || filters?.task) && shown.includes(DISTANCE) ? [{ id: DISTANCE, desc: false }] : [];
}
