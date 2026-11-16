// License: MIT
// The cache keys of the grid's queries. TanStack Query keeps an answer by its key, so the same filters and sort
// must give the same key, and any change must give another. The keys follow the page's one key rule (data/keys.js): the
// rows are Items, then the method that reads them.

import { keyOf } from "../data/keys.js";
import { cleanTexts } from "../explorer_grid/column_filters.js";
import { sortArgs } from "../explorer_grid/sorting.js";

export const PAGE_METHOD = "hub_erp.item_explorer.api.get_page";
export const CHILDREN_METHOD = "hub_erp.item_explorer.api.get_children";

// The filters that change what a call answers, with the blank ones left out: no Item Group, an empty Item Group and
// no Item filters are the same question. Order does not matter (TanStack hashes object keys in order). `columns` is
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
		if (name === "item_filters" && !value.length) continue;
		clean[name] = typeof value === "string" ? value.trim() : value;
	}
	// Compare with means something only with a BOM.
	if (!(clean.bom && clean.compare_with)) {
		delete clean.compare_with;
	}
	return clean;
}

// One list of top rows: the filters, the sort and the page size. A page of another size is another list.
// A compare comes in its own order, so the sort is not part of its key.
export function pageKey(filters, sorting, pageSize) {
	const clean = cleanFilters(filters);
	return keyOf("Item", PAGE_METHOD, clean, clean.compare_with ? {} : sortArgs(sorting), pageSize);
}

// Whether a `pageKey` is a compare's.
export function isCompareKey(key) {
	return !!key?.[2]?.compare_with;
}

// The part of the filters `get_children` reads: Item Group and the text under the column headings choose the top
// rows only. The rows under a row depend on the warehouse the stock is counted in, and on the Item filters.
export function childFilters(filters) {
	const { warehouse, item_filters } = cleanFilters(filters);
	return { warehouse: warehouse || "", item_filters: item_filters || [] };
}

// The rows under one row: they do not depend on the sort, only on the row, its BOM, whether its BOM is open in the
// page already (`alternatives_only`) and `childFilters`.
export function childrenKey(row, filters) {
	return keyOf("Item", CHILDREN_METHOD, row.key, row.bom || "", !!row.alternatives_only, childFilters(filters));
}
