// License: MIT
// The page head's Refresh button spins while the grid is busy (first load, sort, filter, Refresh, more pages), so the
// grid needs no "Loading..." line that pushes the rows down.

// The class that spins the button's icon (grid.css).
export const BUSY_CLASS = "pe-refreshing";

// Marks `button` busy or idle. `button` is a DOM element or null (a grid in a dialog has no such button).
export function showBusy(button, busy) {
	if (!button) return;

	button.classList.toggle(BUSY_CLASS, !!busy);
	button.setAttribute("aria-busy", busy ? "true" : "false");
}
