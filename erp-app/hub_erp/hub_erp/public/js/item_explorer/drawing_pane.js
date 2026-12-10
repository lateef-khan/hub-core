// License: MIT
import { createLink } from "./drawing_link.js";

/**
 * Mounts the pane in `host`. `options`: `grid` (what the grid's mount returned: `store` and `watch`), `view` (the
 * answer of `hub_erp.exploded_view.api.get_view`), `mountViewer` (`hub_erp.exploded_view.mount`), and what the viewer takes
 * as it is: `partInfo`, `itemUrl`, `openButton`, `translate`, `locale`; and `onClose`, called by the close button in the viewer's header.
 * The links' notes show on the drawing. Returns `{viewer, destroy()}`.
 */
export function mountDrawingPane(host, { grid, view, mountViewer, onClose, translate = (text) => text, ...viewerOptions }) {
	const { store } = grid;
	const full = document.createElement("a");
	full.className = "btn btn-xs btn-default";
	full.href = `/app/exploded-view-viewer/${encodeURIComponent(view.name || "")}`;
	full.textContent = "↗";
	full.title = translate("Open the drawing on its own page");
	const close = document.createElement("button");
	close.type = "button";
	close.className = "btn btn-xs btn-default";
	close.textContent = "×";
	close.title = close.ariaLabel = translate("Close the drawing");
	close.addEventListener("click", () => onClose?.());

	let viewer = null;
	const link = createLink({ view, store, translate, onNote: (text) => viewer?.note(text) });
	viewer = mountViewer(host, { ...viewerOptions, view, translate, headButtons: [full, close], ...link.viewerOptions });
	link.bind(viewer);
	store.onPick = link.ticked;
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
