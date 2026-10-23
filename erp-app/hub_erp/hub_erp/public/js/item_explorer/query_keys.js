// License: MIT
// The cache keys of the grid's queries. TanStack Query keeps an answer by its key, so the same filters and sort
// must give the same key, and any change must give another.

import { cleanTexts } from "./column_filters.js";

export const ROOT = "item-explorer";

// The filters that change what a call answers, with the blank ones left out: no Item Group, an empty Item Group and
// Show disabled off are the same question. Order does not matter (TanStack hashes object keys in order). `columns` is
// the text under the column headings, `{column: text}`.
export function cleanFilters(filters) {
	const clean = {};
	for (const [name, value] of Object.entries(filters || {})) {
		if (name === "columns") {
			const texts = cleanTexts(value);
			if (Object.keys(texts).length) clean.columns = texts;
			continue;
		}
		if (value === "" || value === null || value === undefined || value === 0 || value === "0" || value === false) {
			continue;
		}
		clean[name] = typeof value === "string" ? value.trim() : value;
	}
	// Compare with and Show unchanged mean something only with a BOM and a BOM to compare it with.
	if (!(clean.bom && clean.compare_with)) {
		delete clean.compare_with;
		delete clean.show_unchanged;
	}
	return clean;
}

// TanStack Table's sorting state ([{id, desc}], at most one column) as the call's `sort_by` and `sort_order`.
// No sorting: no `sort_by`, so the server keeps its own order (the BOM's order, or Item code).
export function sortArgs(sorting) {
	const first = (sorting || [])[0];
	return first ? { sort_by: first.id, sort_order: first.desc ? "desc" : "asc" } : {};
}

// One list of top rows: the filters, the sort and the page size. A page of another size is another list.
// A compare comes in its own order, so the sort is not part of its key.
export function pageKey(filters, sorting, pageSize) {
	const clean = cleanFilters(filters);
	return [ROOT, "page", clean, clean.compare_with ? {} : sortArgs(sorting), pageSize];
}

// Whether a `pageKey` is a compare's.
export function isCompareKey(key) {
	return !!(key && key[2] && key[2].compare_with);
}

// The part of the filters `get_children` reads: Item Group and the text under the column headings choose the top
// rows only. The rows under a row depend on the warehouse the stock is counted in, and on Show disabled.
export function childFilters(filters) {
	const { warehouse, show_disabled } = cleanFilters(filters);
	return { warehouse: warehouse || "", show_disabled: show_disabled ? 1 : 0 };
}

// The rows under one row: they do not depend on the sort, only on the row, its BOM, whether its BOM is open in the
// page already (`alternatives_only`) and `childFilters`.
export function childrenKey(row, filters) {
	return [ROOT, "children", row.key, row.bom || "", !!row.alternatives_only, childFilters(filters)];
}
