// License: MIT
// The grid's columns, from the columns the server sends (`api.get_columns`).

import { CHANGE_COLUMN } from "./compare.js";

// The columns the server can sort by: the Item's own fields (`items.SORT_FIELDS` on the server, which refuses any
// other). UOM is left out on purpose: the column shows a BOM line's own UOM, the server sorts the Item's stock UOM.
export const SORT_COLUMNS = ["item_code", "item_name", "item_group", "brand"];

const NUMBER_TYPES = ["Float", "Int", "Currency", "Percent"];

// The Item column also holds the tree's indent, the arrow and the BOM and Alt marks.
const ITEM_COLUMN_WIDTH = 320;

// The narrowest a column can be dragged to.
export const MIN_COLUMN_WIDTH = 50;

// `{id, header, size, numeric, sortable, filterable, fieldtype, options, currency}` for each server column.
// `filterable`: a box under the heading. `currency`: what a money column is in (blank: the site's default).
export function toColumns(serverColumns) {
	return serverColumns.map((column) => ({
		id: column.fieldname,
		header: column.label,
		size: column.fieldname === "item_code" ? ITEM_COLUMN_WIDTH : column.width || 120,
		numeric: NUMBER_TYPES.includes(column.fieldtype),
		sortable: SORT_COLUMNS.includes(column.fieldname),
		filterable: !!column.filterable,
		fieldtype: column.fieldtype,
		options: column.options || "",
		currency: column.currency || "",
	}));
}

// In a compare a changed Qty reads `old → new`, so its column is wider.
const COMPARE_WIDTHS = { qty: 130 };

// The columns to draw: the Change column is only there in a compare.
export function visibleColumns(columns, comparing) {
	if (!comparing) return columns.filter((column) => column.id !== CHANGE_COLUMN);
	return columns.map((column) => (column.id in COMPARE_WIDTHS ? { ...column, size: COMPARE_WIDTHS[column.id] } : column));
}

// The figure for a number cell: no trailing zeros ("12", "2.5"), up to three decimals, grouped by the browser's locale.
export function numberText(value) {
	if (value === null || value === undefined || value === "") return "";
	return Number(value).toLocaleString(undefined, { maximumFractionDigits: 3 });
}
