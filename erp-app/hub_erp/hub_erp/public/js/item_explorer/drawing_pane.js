// License: MIT
// The Drawing pane of the Item Explorer: the Exploded View viewer (`hub_erp.exploded_view.mount`) beside the grid, joined to
// it by drawing_link.js. A click on a callout highlights the grid rows of its BOM lines, a tick on a row flies the drawing to
// its callout, and the panel's "Add to Picked" puts a part in the Picked tray.
import { createLink } from "./drawing_link.js";

/**
 * Mounts the pane in `host`. `options`: `grid` (what the grid's mount returned: `store` and `watch`), `view` (the
 * answer of `hub_erp.exploded_view.api.get_view`), `mountViewer` (`hub_erp.exploded_view.mount`), and what the viewer takes
 * as it is: `partInfo`, `itemUrl`, `translate`, `locale`; and `onClose`, called by the header's close button. Returns
 * `{viewer, destroy()}`.
 */
export function mountDrawingPane(host, { grid, view, mountViewer, onClose, translate = (text) => text, ...viewerOptions }) {
	const { store } = grid;
	const header = document.createElement("div");
	header.className = "ie-drawing-head";
	const title = document.createElement("strong");
	title.textContent = view.title || view.name || "";
	const full = document.createElement("a");
	full.className = "btn btn-xs btn-default";
	full.href = `/app/exploded-view-viewer/${encodeURIComponent(view.name || "")}`;
	full.textContent = "\u2197";
	full.title = translate("Open the drawing on its own page");
	const close = document.createElement("button");
	close.type = "button";
	close.className = "btn btn-xs btn-default";
	close.textContent = "\u00d7";
	close.title = close.ariaLabel = translate("Close the drawing");
	close.addEventListener("click", () => onClose && onClose());
	header.append(title, full, close);
	const note = document.createElement("div");
	note.className = "ie-drawing-note text-muted";
	const stage = document.createElement("div");
	host.replaceChildren(header, note, stage);
	const hint = translate("Click a number on the drawing to find its row in the list. Tick a row to fly to its number.");
	const say = (text) => (note.textContent = text || hint);
	say("");

	const link = createLink({ view, store, translate, onNote: say });
	const viewer = mountViewer(stage, { ...viewerOptions, view, translate, ...link.viewerOptions });
	link.bind(viewer);
	store.onPick = link.ticked;
	// The tray can change a pick too, and the panel's buttons say which parts are picked.
	const stops = [
		grid.watch((s) => [...s.picks.keys()].join("\u0000"), () => viewer.refreshActions()),
		grid.watch((s) => s.focusFound, link.foundChanged),
	];
	viewer.whenReady.catch(() => {});

	return {
		viewer,
		destroy() {
			stops.forEach((stop) => stop());
			store.onPick = null;
			store.focus = null;
			store.focusFound = null;
			viewer.destroy();
			host.replaceChildren();
		},
	};
}
