// License: MIT
// The cinematic 2D viewer of an Exploded View: the drawing, a hotspot at each callout, a camera that flies to a callout,
// search, and a side panel with the callout's parts. It is plain DOM with no framework and no framework call of its own,
// so Desk and the shop can both mount it. See `mountViewer`.
import { clamp, frame, limits, overview, toDrawing, zoomAt } from "./camera.js";
import { openDrawing } from "./drawing.js";
import { h, svg } from "./dom.js";
import { createFlight } from "./flight.js";
import { hasBox } from "./boxes.js";
import { neighbour, prepare } from "./hotspots.js";
import { priceText, quantityText, stockStatus } from "./panel.js";
import { buildIndex, search } from "./search.js";
import { moveToPaper, normalizeTurn, regionToView, toPaper, turnedPage, turnTransform } from "./turn.js";

// How long the camera must be still before the sharp picture is drawn, and the margin it is drawn with (of the stage).
export const SETTLE_MS = 250;
const SHARP_MARGIN = 0.15;
// A drag shorter than this many pixels is a click.
const DRAG_PX = 5;
// The box of a hotspot is drawn this many points larger, so a small callout is easier to hit.
const HIT_PAD = 2.2;
// The stock pill's colour; any other stock (out, or all promised) is red.
const PILL_COLOURS = { in: "green", unknown: "gray" };

/**
 * Mounts the viewer in `host`. `options`:
 * - `view`: the answer of `hub_erp.exploded_view.api.get_view`. Its `turn` (0, 90, 180 or 270 degrees clockwise) is how far the
 *   page is turned to stand upright: the viewer draws it turned, with the hotspots, leader lines and clicks turned to match,
 *   while the hotspots stay in the page's own space;
 * - `partInfo(itemCodes)`: a promise of the answer of `get_part_info` for the codes (price and stock);
 * - `itemUrl(itemCode)`: the address of a part's page (default: Desk's Item form); with no address the panel has no button
 *   to it;
 * - `openLabel`: the label of the panel's button to the first part's page (default "Open the Item");
 * - `lineView(line)`: the block of one BOM line in the panel, in place of the Desk one (code, quantity, price, stock):
 *   `{node, show(info)}`. `show` is called with the line's entry of the `partInfo` answer (undefined when the call failed);
 * - `source`: the last line of the panel when no callout is selected (default "Drawing … · BOM …");
 * - `callout`: a callout number to fly to once the drawing is up;
 * - `onSelect(callout|null)`: called when the selection changes;
 * - `lineAction`: a button under each BOM line of the panel, `{label, doneLabel, isDone(line), run(line)}`. `run` is called
 *   with the line when the button is pressed; the button reads `doneLabel` and is off while `isDone(line)` is true;
 * - `translate(text)`: the translation of a message, `{0}` marks a value (default: as is);
 * - `locale`: the language for numbers and prices;
 * - `edit`: the hotspot editor (`createEditor` in editor.js). With it the viewer lets the editor take pointer gestures on
 *   the drawing and keys, fill the side panel and the tool row, and draw its handles; the hotspots can then be replaced
 *   with `setHotspots`.
 * Returns `{select(callout, place), reset(), camera(), refreshActions(), whenReady, destroy()}`. `whenReady` resolves when the drawing is
 * on the stage (or rejects with why it could not be).
 */
export function mountViewer(host, options) {
	const { view } = options;
	const editor = options.edit || null;
	const translate = options.translate || ((text) => text);
	const t = (text, ...values) => translate(text).replace(/\{(\d+)\}/g, (_m, i) => values[i] ?? "");
	const itemUrl = options.itemUrl || ((code) => `/app/item/${encodeURIComponent(code)}`);
	const locale = options.locale;
	let hotspots = [];
	let byCallout = new Map();
	let index = [];
	const abort = new AbortController();
	const listen = (target, type, fn, extra = {}) => target.addEventListener(type, fn, { ...extra, signal: abort.signal });
	const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");

	// ---- the page ----
	const title = h("div", { class: "ev-title" }, view.title || view.item, h("small", {}, ""));
	const input = h("input", {
		type: "search",
		placeholder: t("Search a callout, part code or name"),
		autocomplete: "off",
		role: "combobox",
		"aria-expanded": "false",
		"aria-label": t("Search a callout, part code or name"),
	});
	const results = h("div", { class: "ev-results", role: "listbox" });
	const zoomIn = h("button", { class: "btn btn-default btn-sm ev-tool", type: "button", "aria-label": t("Zoom in"), title: t("Zoom in") }, "+");
	const zoomOut = h("button", { class: "btn btn-default btn-sm ev-tool", type: "button", "aria-label": t("Zoom out"), title: t("Zoom out") }, "−");
	const resetButton = h("button", { class: "btn btn-default btn-sm ev-tool", type: "button", "aria-label": t("Whole drawing"), title: t("Whole drawing (Esc)") }, "⤢");
	const tools = h("div", { class: "ev-tools" }, zoomOut, zoomIn, resetButton);
	const world = h("div", { class: "ev-world" });
	const overlay = svg("svg", { class: "ev-overlay" });
	const state = h("div", { class: "ev-badge" });
	const tip = h("div", { class: "ev-tip" });
	const loading = h("div", { class: "ev-loading", role: "status" }, t("Drawing the page…"));
	const stage = h("div", { class: "ev-stage" }, world, h("div", { class: "ev-badges" }, state), tip, loading, h("div", { class: "ev-hint" }, t("Drag to move · scroll to zoom · Esc for the whole drawing")));
	const side = h("aside", { class: "ev-side" });
	const root = h(
		"div",
		{ class: "ev-viewer", tabindex: "-1" },
		h(
			"div",
			{ class: "ev-main" },
			h("div", { class: "ev-head" }, title, h("div", { class: "ev-search" }, input, results), tools),
			stage
		),
		side
	);
	host.replaceChildren(root);
	// The page's shape, for a style that sizes the stage to it (the form's editor).
	const shape = () => root.style.setProperty("--ev-aspect", `${page.width} / ${page.height}`);

	// ---- the camera ----
	// The camera, the stage and the picture are in the space of the page turned upright (`page`). The hotspots, and what the
	// editor changes, are in the page's own space (`paper`). `turn` says how one becomes the other.
	const turn = normalizeTurn(view.turn);
	let paper = { width: view.page_width, height: view.page_height };
	let page = turnedPage(turn, paper);
	shape();
	let box = { width: 0, height: 0 };
	let camera = { cx: page.width / 2, cy: page.height / 2, k: 1 };
	let drawing = null;
	let selected = null;
	let sharp = null;
	let settleTimer = null;
	let destroyed = false;

	const bounds = () => ({ stage: box, page });
	// The camera that frames a hotspot, and the page point under a stage pixel.
	const framing = (hotspot) => frame(regionToView(turn, paper, hotspot.region), box, page);
	const paperPoint = (sx, sy) => toPaper(turn, paper)(...toDrawing(camera, box, sx, sy));
	const flight = createFlight({
		read: () => camera,
		write: (next) => apply(next),
		bounds,
		reducedMotion: () => motionQuery.matches,
		now: () => performance.now(),
		request: (fn) => requestAnimationFrame(fn),
		cancel: (id) => cancelAnimationFrame(id),
	});

	function measure() {
		const rect = stage.getBoundingClientRect();
		box = { width: rect.width, height: rect.height };
	}

	function apply(next) {
		camera = next;
		editor?.camera(camera);
		world.style.transform = `translate(${box.width / 2 - camera.cx * camera.k}px, ${box.height / 2 - camera.cy * camera.k}px) scale(${camera.k})`;
		dropSharp();
		clearTimeout(settleTimer);
		settleTimer = setTimeout(sharpen, SETTLE_MS);
		showState();
	}

	// "Callout 37 · 3.2×": what is selected and how far in the camera is, as a multiple of the whole drawing.
	function showState() {
		const zoom = box.width ? camera.k / limits(box, page).fit : 1;
		state.replaceChildren(
			h("strong", {}, selected ? t("Callout {0}", selected.callout) : t("Whole drawing")),
			` · ${zoom.toFixed(1)}×`
		);
	}

	function set(next) {
		flight.stop();
		apply(clamp(next, box, page));
	}

	// While the camera moves only the motion picture shows. When it has been still a moment, the part the stage shows is
	// drawn at the size it is shown and laid over it.
	function dropSharp() {
		if (sharp) {
			sharp.task?.cancel();
			sharp.canvas?.remove();
			sharp = null;
		}
	}

	function sharpen() {
		if (destroyed || !drawing || !box.width) return;
		const dpr = window.devicePixelRatio || 1;
		const pxPerPt = camera.k * dpr;
		// The motion picture already has this many pixels per point; no need to draw more.
		if (pxPerPt <= drawing.motionScale * 1.05) return;
		const [left, top] = toDrawing(camera, box, 0, 0);
		const [right, bottom] = toDrawing(camera, box, box.width, box.height);
		const grow = SHARP_MARGIN * Math.max(right - left, bottom - top);
		const mine = { canvas: null, task: drawing.sharpen({ x0: left - grow, y0: top - grow, x1: right + grow, y1: bottom + grow }, pxPerPt) };
		sharp = mine;
		mine.task.promise.then(
			(done) => {
				if (sharp !== mine || destroyed) return;
				const { canvas } = done;
				Object.assign(canvas.style, { left: `${done.x}px`, top: `${done.y}px`, width: `${done.width}px`, height: `${done.height}px` });
				canvas.className = "ev-sharp";
				overlay.before(canvas);
				mine.canvas = canvas;
			},
			() => {} // cancelled: the camera moved on
		);
	}

	// ---- the overlay: a box at each callout, and what the selection draws ----
	// Everything below is drawn in the page's own space, inside one group that turns it to the page the camera sees.
	const sheet = svg("g", {}, overlay);
	function layOverlay() {
		overlay.setAttribute("viewBox", `0 0 ${page.width} ${page.height}`);
		overlay.setAttribute("width", page.width);
		overlay.setAttribute("height", page.height);
		const transform = turnTransform(turn, paper);
		if (transform) sheet.setAttribute("transform", transform);
		else sheet.removeAttribute("transform");
	}
	layOverlay();
	const veil = svg("path", { class: "ev-veil" }, sheet);
	const hitLayer = svg("g", {}, sheet);
	const selectionLayer = svg("g", { class: "ev-selection" }, sheet);
	// The editor draws its handles in a layer above the rest. The box of a hotspot is drawn as it is saved when editing.
	const editLayer = editor ? svg("g", { class: "ev-edit" }, sheet) : null;
	const pad = editor ? 0 : HIT_PAD;

	// Takes the view's hotspots (the `hotspots` of `get_view`): the boxes on the drawing, the search index and the groups of
	// places of one callout.
	function load(rows) {
		({ hotspots, byCallout } = prepare({ hotspots: rows }));
		index = buildIndex(byCallout);
		hitLayer.replaceChildren();
		for (const hotspot of hotspots) {
			const { box: b } = hotspot;
			const at = hasBox(b) ? { x: b.x - pad, y: b.y - pad, width: b.w + 2 * pad, height: b.h + 2 * pad } : {};
			hotspot.rect = svg("rect", { class: "ev-hit", ...at, rx: 1.6, "data-index": hotspot.index }, hitLayer);
		}
		title.querySelector("small").textContent = ` ${t("{0} callouts on {1} parts", hotspots.length, byCallout.size)}`;
	}
	load(view.hotspots);

	function drawSelection(hotspot) {
		selectionLayer.replaceChildren();
		for (const other of hotspots) other.rect.classList.remove("active", "same");
		if (!hotspot) {
			veil.classList.remove("on");
			return;
		}
		for (const other of byCallout.get(hotspot.callout)) other.rect.classList.add("same");
		hotspot.rect.classList.replace("same", "active");
		const cx = hotspot.box.x + hotspot.box.w / 2;
		const cy = hotspot.box.y + hotspot.box.h / 2;
		for (const [ax, ay] of hotspot.anchors) {
			svg("path", { class: "ev-leader", d: `M${cx} ${cy}L${ax} ${ay}` }, selectionLayer);
			svg("circle", { class: "ev-ring", cx: ax, cy: ay, r: 3 }, selectionLayer);
			svg("circle", { class: "ev-anchor", cx: ax, cy: ay, r: 1.6 }, selectionLayer);
		}
		svg("circle", { class: "ev-ring", cx, cy, r: Math.max(hotspot.box.w, hotspot.box.h) / 2 + 3 }, selectionLayer);
		// De-emphasise the rest of the drawing: a veil with a hole around the part's area. Not while editing: the editor
		// needs to see all of it.
		if (editor) return;
		const r = hotspot.region;
		const m = 14;
		veil.setAttribute("d", `M-2000 -2000H${paper.width + 2000}V${paper.height + 2000}H-2000Z M${r.x0 - m} ${r.y0 - m}V${r.y1 + m}H${r.x1 + m}V${r.y0 - m}Z`);
		veil.classList.add("on");
	}

	// `fly` false keeps the camera where it is: the editor selects a box it has just been given without moving the drawing.
	function select(hotspot, { fly = true } = {}) {
		selected = hotspot;
		drawSelection(hotspot);
		// A stage with no size (its tab is hidden) has no camera; the resize that shows it puts the camera on the selection.
		if (hotspot) {
			if (fly && box.width) flight.flyTo(framing(hotspot));
			showPart(hotspot);
		} else {
			if (fly && box.width) flight.flyTo(overview(box, page));
			showOverview();
		}
		showState();
		editor?.selected(hotspot);
		options.onSelect?.(hotspot ? hotspot.callout : null);
	}

	// Replaces the hotspots (the editor does, after every change). `keep` is the index of the hotspot to stay selected, or
	// null. The camera, the side panel and `onSelect` are left alone.
	function setHotspots(rows, keep = null) {
		load(rows);
		selected = keep !== null && hotspots[keep] ? hotspots[keep] : null;
		drawSelection(selected);
		showState();
	}

	// ---- the side panel ----
	let infoRequest = 0;
	// The line action buttons now in the panel, with their lines.
	let actions = [];

	// Sets a line action button to what `isDone` says. The caller calls it when the thing the action changes is changed
	// elsewhere (`refreshActions`).
	function paintAction({ line, button }) {
		const done = Boolean(options.lineAction.isDone(line));
		button.textContent = done ? options.lineAction.doneLabel : options.lineAction.label;
		button.disabled = done;
		button.setAttribute("aria-pressed", String(done));
	}

	function makeAction(line) {
		if (!options.lineAction) return null;
		const button = h("button", { type: "button", class: "btn btn-default btn-sm ev-line-action" });
		const action = { line, button };
		button.addEventListener("click", () => {
			options.lineAction.run(line);
			paintAction(action);
		});
		paintAction(action);
		actions.push(action);
		return button;
	}

	function showOverview() {
		infoRequest++;
		actions = [];
		const own = editor?.panel(null);
		if (own) return side.replaceChildren(...own);
		const counted = view.callout_field ? "" : t("The site has not chosen the BOM Item field that holds the callout number (Exploded View Settings), so no callout has parts.");
		side.replaceChildren(
			h("div", { class: "ev-eyebrow" }, t("Select a callout")),
			h("div", { class: "ev-name" }, t("Find a spare part")),
			h("div", { class: "ev-desc" }, t("Click a number on the drawing, or search by callout number, part code or name.")),
			counted && h("div", { class: "ev-note" }, counted),
			h("div", { class: "ev-source" }, options.source ?? t("Drawing {0} · BOM {1}", view.title || view.name, view.bom || "–"))
		);
	}

	function showPart(hotspot) {
		actions = [];
		const own = editor?.panel(hotspot);
		if (own) return side.replaceChildren(...own);
		const lines = hotspot.lines;
		const places = byCallout.get(hotspot.callout);
		const place = places.indexOf(hotspot) + 1;
		const sheet = h("div", { class: "ev-sheet" });
		const children = [h("div", { class: "ev-eyebrow" }, t("Callout {0}", hotspot.callout))];
		if (!lines.length) {
			children.push(
				h("div", { class: "ev-name" }, t("Not on the BOM")),
				h("div", { class: "ev-desc" }, view.callout_field ? t("No line of BOM {0} has callout number {1}.", view.bom || "–", hotspot.callout) : t("No BOM field is chosen for the callout number."))
			);
		} else {
			const first = lines[0];
			children.push(h("div", { class: "ev-name" }, first.item_name || first.item_code), sheet);
		}
		if (places.length > 1) {
			children.push(
				h(
					"div",
					{ class: "ev-places" },
					h("button", { type: "button", class: "btn btn-default btn-xs ev-step", "aria-label": t("Previous place on the drawing"), onclick: () => select(neighbour(byCallout, hotspot, -1)) }, "‹"),
					h("span", {}, t("Drawn {0} times ({1} of {0})", places.length, place)),
					h("button", { type: "button", class: "btn btn-default btn-xs ev-step", "aria-label": t("Next place on the drawing"), onclick: () => select(neighbour(byCallout, hotspot, 1)) }, "›")
				)
			);
		}
		children.push(
			h(
				"div",
				{ class: "ev-actions" },
				lines.length > 0 && itemUrl(lines[0].item_code) && h("a", { class: "btn btn-primary btn-sm", href: itemUrl(lines[0].item_code) }, options.openLabel || t("Open the Item")),
				h("button", { type: "button", class: "btn btn-default btn-sm", onclick: () => select(null) }, t("Whole drawing"))
			)
		);
		side.replaceChildren(...children);
		if (lines.length) fillSheet(sheet, lines);
	}

	// One block per BOM line: its name, code and quantity at once, and the ERP's price and stock when they arrive. An answer
	// for a callout the user has left is dropped.
	function fillSheet(sheet, lines) {
		const ticket = ++infoRequest;
		if (options.lineView) return fillOwnSheet(sheet, lines, ticket);
		const blocks = lines.map((line, i) => {
			const live = h("span", { class: "indicator-pill gray ev-live" }, h("span", { class: "ev-spinner", "aria-hidden": "true" }), t("Loading"));
			const price = h("span", {}, "…");
			const block = h(
				"div",
				{ class: "ev-line" },
				i > 0 && h("div", { class: "ev-line-name" }, line.item_name || line.item_code),
				live,
				h("div", { class: "ev-rows" }, row(t("Part code"), h("a", { href: itemUrl(line.item_code) }, line.item_code)), row(t("Quantity in the machine"), `${quantityText(line.qty, locale)} ${line.uom || ""}`.trim()), row(t("Price"), price)),
				makeAction(line)
			);
			return { line, live, price, block };
		});
		sheet.replaceChildren(...blocks.map((entry) => entry.block));
		const done = (entry, info) => {
			const status = stockStatus(info);
			const text = {
				in: t("In stock: {0}", quantityText(status.quantity, locale)),
				reserved: t("All stock is promised to orders"),
				out: t("Out of stock"),
				unknown: t("Stock not available"),
			}[status.kind];
			entry.live.className = `indicator-pill ${PILL_COLOURS[status.kind] || "red"} ev-live`;
			entry.live.textContent = text;
			entry.price.textContent = priceText(info, locale) || (info?.price_hidden ? t("Not shown to you") : t("No price"));
		};
		const codes = lines.map((line) => line.item_code);
		Promise.resolve(options.partInfo?.(codes)).then(
			(answer) => ticket === infoRequest && blocks.forEach((entry) => done(entry, answer?.[entry.line.item_code])),
			() => ticket === infoRequest && blocks.forEach((entry) => done(entry, null))
		);
	}

	// The same with the caller's block for each line (`lineView`).
	function fillOwnSheet(sheet, lines, ticket) {
		const views = lines.map((line) => options.lineView(line));
		sheet.replaceChildren(
			...lines.map((line, i) => h("div", { class: "ev-line" }, i > 0 && h("div", { class: "ev-line-name" }, line.item_name || line.item_code), views[i].node))
		);
		const codes = lines.map((line) => line.item_code);
		Promise.resolve(options.partInfo?.(codes)).then(
			(answer) => ticket === infoRequest && views.forEach((view, i) => view.show(answer?.[lines[i].item_code])),
			() => ticket === infoRequest && views.forEach((view) => view.show(undefined))
		);
	}

	function row(label, value) {
		return h("div", { class: "ev-row" }, h("span", {}, label), h("span", {}, value));
	}

	// ---- search ----
	let hits = [];
	let cursor = 0;

	function closeResults() {
		results.classList.remove("open");
		input.setAttribute("aria-expanded", "false");
	}

	function showResults() {
		hits = search(index, input.value);
		cursor = 0;
		if (!input.value.trim()) return closeResults();
		results.replaceChildren(
			...(hits.length
				? hits.map((entry, i) =>
						h(
							"div",
							{ class: "ev-result", role: "option", "data-hit": i, "aria-selected": String(i === 0) },
							h("b", {}, entry.callout),
							h("span", {}, entry.name || t("Not on the BOM"), h("br"), h("em", {}, (entry.code ? `${entry.code} · ` : "") + t("drawn {0}×", entry.places)))
						)
					)
				: [h("div", { class: "ev-result ev-none" }, t("No callout matches “{0}”.", input.value))])
		);
		results.classList.add("open");
		input.setAttribute("aria-expanded", "true");
	}

	function pick(i) {
		const entry = hits[i];
		if (!entry) return;
		closeResults();
		input.blur();
		select(byCallout.get(entry.callout)[0]);
	}

	listen(input, "input", showResults);
	listen(input, "keydown", (event) => {
		if (event.key === "ArrowDown" || event.key === "ArrowUp") {
			event.preventDefault();
			cursor = (cursor + (event.key === "ArrowDown" ? 1 : hits.length - 1)) % Math.max(1, hits.length);
			results.querySelectorAll("[data-hit]").forEach((node, i) => node.setAttribute("aria-selected", String(i === cursor)));
		} else if (event.key === "Enter") {
			event.preventDefault();
			pick(cursor);
		} else if (event.key === "Escape") {
			event.stopPropagation();
			closeResults();
		}
	});
	listen(results, "pointerdown", (event) => {
		const node = event.target.closest("[data-hit]");
		if (node) {
			event.preventDefault();
			pick(Number(node.dataset.hit));
		}
	});
	listen(input, "blur", () => setTimeout(closeResults, 120));

	// ---- input: click, drag, wheel, pinch, keys ----
	const pointers = new Map();
	let downAt = null;
	let moved = false;
	let pinch = null;
	// The id of the pointer whose gesture the editor has taken (a box being drawn, moved or resized), or null.
	let grab = null;
	const local = (event) => {
		const rect = stage.getBoundingClientRect();
		return [event.clientX - rect.left, event.clientY - rect.top];
	};

	listen(stage, "pointerdown", (event) => {
		try {
			stage.setPointerCapture(event.pointerId);
		} catch {
			// a synthetic pointer cannot be captured
		}
		root.focus({ preventScroll: true });
		if (grab !== null) return;
		pointers.set(event.pointerId, local(event));
		if (editor && pointers.size === 1) {
			const at = event.target.closest?.(".ev-hit");
			const [sx, sy] = local(event);
			if (editor.pointerdown(event, { point: paperPoint(sx, sy), hotspot: at ? hotspots[Number(at.dataset.index)] : null })) {
				grab = event.pointerId;
				return;
			}
		}
		if (pointers.size === 1) {
			downAt = local(event);
			moved = false;
		} else if (pointers.size === 2) {
			const [a, b] = [...pointers.values()];
			pinch = { distance: Math.hypot(a[0] - b[0], a[1] - b[1]), k: camera.k };
			moved = true;
		}
	});
	listen(stage, "pointermove", (event) => {
		const point = local(event);
		if (grab !== null) {
			if (event.pointerId === grab) editor.pointermove(event, { point: paperPoint(point[0], point[1]) });
			return;
		}
		if (!pointers.has(event.pointerId)) return hover(event, point);
		const previous = pointers.get(event.pointerId);
		pointers.set(event.pointerId, point);
		if (pointers.size === 2 && pinch) {
			const [a, b] = [...pointers.values()];
			const distance = Math.hypot(a[0] - b[0], a[1] - b[1]);
			flight.stop();
			set(zoomAt(camera, box, page, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (pinch.k * distance) / pinch.distance / camera.k));
			return;
		}
		if (!moved && Math.hypot(point[0] - downAt[0], point[1] - downAt[1]) > DRAG_PX) {
			moved = true;
			stage.classList.add("dragging");
		}
		if (moved) set({ k: camera.k, cx: camera.cx - (point[0] - previous[0]) / camera.k, cy: camera.cy - (point[1] - previous[1]) / camera.k });
	});
	const release = (event) => {
		if (grab !== null) {
			if (event.pointerId !== grab) return;
			grab = null;
			pointers.clear();
			const [sx, sy] = local(event);
			editor.pointerup(event, { point: paperPoint(sx, sy), cancelled: event.type === "pointercancel" });
			return;
		}
		pointers.delete(event.pointerId);
		if (pointers.size < 2) pinch = null;
		if (pointers.size) return;
		stage.classList.remove("dragging");
		if (!moved && event.type === "pointerup") {
			const node = document.elementFromPoint(event.clientX, event.clientY);
			const at = node?.closest?.(".ev-hit");
			if (at) select(hotspots[Number(at.dataset.index)]);
		}
	};
	listen(stage, "pointerup", release);
	listen(stage, "pointercancel", release);
	listen(
		stage,
		"wheel",
		(event) => {
			event.preventDefault();
			const [sx, sy] = local(event);
			set(zoomAt(camera, box, page, sx, sy, Math.exp(-event.deltaY * 0.0016)));
		},
		{ passive: false }
	);
	listen(stage, "dblclick", (event) => {
		const [sx, sy] = local(event);
		const [x, y] = toDrawing(camera, box, sx, sy);
		flight.flyTo({ cx: x, cy: y, k: camera.k * 2 });
	});
	function hover(event, point) {
		editor?.hover(paperPoint(point[0], point[1]));
		const rect = event.target.closest?.(".ev-hit");
		if (!rect) return tip.classList.remove("show");
		const hotspot = hotspots[Number(rect.dataset.index)];
		const line = hotspot.lines[0];
		tip.textContent = `${hotspot.callout} · ${line ? line.item_name || line.item_code : t("Not on the BOM")}`;
		tip.style.left = `${point[0]}px`;
		tip.style.top = `${point[1]}px`;
		tip.classList.add("show");
	}
	listen(stage, "pointerleave", () => tip.classList.remove("show"));
	zoomIn.onclick = () => flight.flyTo({ ...camera, k: camera.k * 1.8 });
	zoomOut.onclick = () => flight.flyTo({ ...camera, k: camera.k / 1.8 });
	resetButton.onclick = () => select(null);
	listen(root, "keydown", (event) => {
		if (event.target === input || event.target.closest?.("input, textarea, select")) return;
		if (editor?.keydown(event)) {
			event.preventDefault();
			return;
		}
		if (event.key === "Escape") select(null);
		else if (event.key === "+" || event.key === "=") zoomIn.click();
		else if (event.key === "-") zoomOut.click();
		else if (event.key === "/") {
			event.preventDefault();
			input.focus();
		}
	});

	// ---- start ----
	const observer = new ResizeObserver(() => {
		measure();
		if (!box.width) return;
		if (selected) flight.flyTo(framing(selected), { instant: true });
		else set(overview(box, page));
	});
	observer.observe(stage);
	measure();
	editor?.attach({
		stage,
		layer: editLayer,
		toolbar: tools,
		page: () => paper,
		paperMove: (dx, dy) => moveToPaper(turn, dx, dy),
		camera: () => camera,
		hotspots: () => hotspots,
		select,
		setHotspots,
		setSide: (nodes) => side.replaceChildren(...nodes.filter((node) => node !== null && node !== undefined && node !== false)),
		focus: () => root.focus({ preventScroll: true }),
		busy: (on) => stage.classList.toggle("editing", on),
		preview: (hotspot, b) => {
			const rect = hotspot.rect;
			rect.setAttribute("x", b.x - pad);
			rect.setAttribute("y", b.y - pad);
			rect.setAttribute("width", b.w + 2 * pad);
			rect.setAttribute("height", b.h + 2 * pad);
		},
		translate: t,
	});
	if (box.width) set(overview(box, page));
	showOverview();

	async function open() {
		try {
			const opened = await openDrawing(view);
			if (destroyed) return opened.destroy();
			drawing = opened;
			// The world is the record's page in points, turned upright; the motion picture is scaled to it.
			paper = { width: opened.width, height: opened.height };
			page = opened.shown;
			shape();
			layOverlay();
			opened.motionScale = opened.motion.width / page.width;
			Object.assign(opened.motion.style, { width: `${page.width}px`, height: `${page.height}px` });
			opened.motion.className = "ev-motion";
			Object.assign(world.style, { width: `${page.width}px`, height: `${page.height}px` });
			world.append(opened.motion, overlay);
			await opened.ready;
			loading.remove();
			if (box.width) {
				if (selected) flight.flyTo(framing(selected), { instant: true });
				else set(overview(box, page));
			}
			const wanted = options.callout && byCallout.get(String(options.callout).trim());
			if (wanted) select(wanted[0]);
		} catch (error) {
			loading.className = "ev-loading ev-failed";
			loading.textContent = t("The drawing could not be opened: {0}", error?.message || error);
			throw error;
		}
	}
	const whenReady = open();

	return {
		select: (callout, place = 0) => {
			const places = byCallout.get(String(callout).trim());
			if (places) select(places[Math.min(place, places.length - 1)]);
			return Boolean(places);
		},
		reset: () => select(null),
		refreshActions: () => actions.forEach(paintAction),
		setHotspots,
		camera: () => ({ ...camera }),
		selected: () => (selected ? selected.callout : null),
		whenReady,
		destroy() {
			destroyed = true;
			abort.abort();
			observer.disconnect();
			editor?.destroy();
			flight.stop();
			clearTimeout(settleTimer);
			dropSharp();
			host.replaceChildren();
			return whenReady.then(
				() => drawing?.destroy(),
				() => {}
			);
		},
	};
}
