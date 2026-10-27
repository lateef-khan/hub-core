// License: MIT
// The sort of an explorer's grid. The server sorts, so the sort goes with each call.

// TanStack Table's sorting state ([{id, desc}], at most one column) as the call's `sort_by` and `sort_order`.
// No sorting: no `sort_by`, so the server keeps its own order.
export function sortArgs(sorting) {
	const first = (sorting || [])[0];
	return first ? { sort_by: first.id, sort_order: first.desc ? "desc" : "asc" } : {};
}
