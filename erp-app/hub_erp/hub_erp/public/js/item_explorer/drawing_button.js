// License: MIT
// What the page head shows for the Drawing pane. No DOM here, so the rules can be tested without a browser.

/**
 * The page-head control for the drawings of the chosen BOM. `views`: `[{view, title}]` (the answer of `drawings_for_bom`),
 * `open`: the name of the view in the pane, or "". Returns null for no drawing; for one drawing a plain button
 * (`{kind: "button", active}`: the same button closes the pane); for several a group (`{kind: "group", items, hide}`:
 * one item for each drawing, and a "Hide drawing" item while the pane is open).
 */
export function drawingControl(views, open = "") {
	if (!views.length) return null;
	if (views.length === 1) return { kind: "button", active: open === views[0].view };
	return {
		kind: "group",
		items: views.map(({ view, title }) => ({ view, title: title || view, active: view === open })),
		hide: !!open,
	};
}

/** Whether to tell the user the BOM has a drawing: it has one, the pane is shut, and the user has not opened a drawing yet. */
export function showDrawingHint({ hasDrawing, open, seen }) {
	return hasDrawing && !open && !seen;
}

/** The view a click on a machine row opens: the one a link asked for, else the first. "" when the BOM has none. */
export function viewToOpen(views, wanted = "") {
	if (wanted && views.some(({ view }) => view === wanted)) return wanted;
	return views.length ? views[0].view : "";
}
