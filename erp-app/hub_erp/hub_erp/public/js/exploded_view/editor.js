// License: MIT
// The hotspot editor: staff add, move, resize and delete the callout boxes on the drawing and set their numbers. It is
// given to the viewer (`mountViewer(host, {view, edit})`), which hands it the pointer gestures on the drawing and the keys,
// and shows what it puts in the side panel and the tool row. The logic is in boxes.js (geometry), store.js (the
// callouts and their undo), callouts.js (numbers against the BOM) and rows.js (the form's rows); this file is the DOM.
import { boxAround, boxFromPoints, clampBox, handleAt, hasBox, handlePoints, moveBox, resizeBox, typicalSize } from "./boxes.js";
import { calloutKey, linesFor, tally, unusedNumbers } from "./callouts.js";
import { h, svg } from "./dom.js";
import { viewRows } from "./rows.js";
import { createStore } from "./store.js";

// A drag shorter than this many screen pixels is a click.
const CLICK_PX = 4;
// A handle is drawn this many screen pixels wide.
const HANDLE_DRAW_PX = 8;
// The arrow keys move the selected box this many points, and ten times that with Shift.
const NUDGE = 1;
// How many BOM numbers with no callout the side panel lists.
const LISTED = 40;
const CURSORS = { nw: "nwse-resize", se: "nwse-resize", ne: "nesw-resize", sw: "nesw-resize", n: "ns-resize", s: "ns-resize", e: "ew-resize", w: "ew-resize" };

/**
 * `spots`: the callouts to edit (`spotsFromRows`); `callouts`: the BOM lines by callout number (the `callouts` of
 * `get_view`); `onChange(spots)`: called after every change (also undo and redo); `save()`: what the Save button does.
 * Returns the editor to give to the viewer as `edit`, with `reset(spots, callouts)` to take new callouts (after a save),
 * `setCallouts(callouts)` to take another BOM's lines, and `store`.
 */
export function createEditor({ spots, callouts, onChange, save }) {
	const store = createStore(spots);
	let known = callouts || {};
	let api = null;
	let unsubscribe = () => {};
	let silent = false;
	let mode = "select";
	let armed = "";
	let selectedKey = null;
	let panelKey = null;
	let gesture = null;
	let fields = null;
	let buttons = null;
	let handles = null;
	let draft = null;
	const t = (text, ...values) => (api ? api.translate(text, ...values) : text);

	const selectedSpot = () => (selectedKey ? store.find(selectedKey) : undefined);
	const boxOf = (spot) => ({ x: spot.x, y: spot.y, w: spot.w, h: spot.h });
	const hotspotOf = (key) => api.hotspots()[store.get().findIndex((spot) => spot.key === key)];
	// The box of a spot as drawn now: the one being dragged is not yet in the store.
	const liveBox = (spot) => (gesture && gesture.key === spot.key && gesture.now) || boxOf(spot);

	// ---- after every change ----
	function refresh() {
		const all = store.get();
		let at = selectedKey ? all.findIndex((spot) => spot.key === selectedKey) : -1;
		if (at >= 0 && !hasBox(all[at])) at = -1;
		if (at < 0) selectedKey = null;
		api.setHotspots(viewRows(all, known), at < 0 ? null : at);
		decorate();
		drawHandles();
		syncPanel();
		syncTools();
		if (!silent) onChange?.(all);
	}

	// What a person should look at: a callout nobody has checked, one with no number, one whose number no BOM line has.
	function decorate() {
		const all = store.get();
		api.hotspots().forEach((hotspot, i) => {
			const spot = all[i];
			const number = calloutKey(spot.callout_number);
			hotspot.rect.classList.toggle("unchecked", !spot.checked);
			hotspot.rect.classList.toggle("blank", !number);
			hotspot.rect.classList.toggle("lonely", Boolean(number) && !linesFor(known, number).length);
		});
	}

	function drawHandles() {
		handles.replaceChildren();
		const spot = selectedSpot();
		if (!spot) return;
		const k = api.camera().k;
		const b = liveBox(spot);
		svg("rect", { class: "ev-outline", x: b.x, y: b.y, width: b.w, height: b.h, "stroke-width": 1.4 / k }, handles);
		const size = HANDLE_DRAW_PX / k;
		for (const [name, [x, y]] of Object.entries(handlePoints(b))) {
			svg("rect", { class: "ev-handle", "data-handle": name, x: x - size / 2, y: y - size / 2, width: size, height: size, "stroke-width": 1.2 / k }, handles);
		}
	}

	function drawDraft(b) {
		draft.replaceChildren();
		if (b) svg("rect", { class: "ev-draft", x: b.x, y: b.y, width: b.w, height: b.h, "stroke-width": 1.4 / api.camera().k }, draft);
	}

	// ---- editing ----
	function setMode(next, number = "") {
		mode = next;
		armed = number;
		api.stage.classList.toggle("adding", mode === "add");
		syncPanel(true);
		syncTools();
		api.focus();
	}

	function setNumber(value) {
		const spot = selectedSpot();
		if (spot) store.update(spot.key, { callout_number: value, checked: 1 });
	}

	function setBox(patch) {
		const spot = selectedSpot();
		if (!spot) return;
		const next = { ...boxOf(spot), ...patch };
		store.update(spot.key, { ...clampBox(next, api.page()), checked: 1 });
	}

	function remove() {
		const spot = selectedSpot();
		if (spot) store.remove(spot.key);
		api.focus();
	}

	function nudge(dx, dy) {
		const spot = selectedSpot();
		if (spot) store.update(spot.key, { ...moveBox(boxOf(spot), dx, dy, api.page()), checked: 1 });
	}

	function selectIndex(i, options) {
		api.select(api.hotspots()[i], options);
		api.focus();
	}

	const toCheck = (spot) => !spot.checked && hasBox(spot);

	function nextUnchecked() {
		const all = store.get();
		const from = selectedKey ? all.findIndex((spot) => spot.key === selectedKey) : -1;
		for (let step = 1; step <= all.length; step++) {
			const i = (from + step) % all.length;
			if (toCheck(all[i])) return selectIndex(i);
		}
	}

	// ---- the side panel ----
	function syncPanel(force = false) {
		if (mode === "add") return api.setSide(addPanel());
		const spot = selectedSpot();
		if (!spot) return api.setSide(overviewPanel());
		if (force || panelKey !== spot.key) api.setSide(selectedPanel(spot));
		else fillSelected(spot);
	}

	function addPanel() {
		panelKey = null;
		return [
			h("div", { class: "ev-eyebrow" }, t("Add a callout")),
			h("div", { class: "ev-name" }, armed ? t("Callout {0}", armed) : t("Place a callout")),
			h("div", { class: "ev-desc" }, t("Click the drawing where the number is, or drag a box around it. Esc to stop.")),
			h("div", { class: "ev-actions" }, h("button", { type: "button", class: "btn btn-default btn-sm", onclick: () => setMode("select") }, t("Cancel"))),
		];
	}

	function overviewPanel() {
		panelKey = null;
		const counts = tally(store.get(), known);
		const unused = unusedNumbers(known, store.get());
		const row = (label, value, bad) => h("div", { class: "ev-row" }, h("span", {}, label), h("span", { class: bad && value ? "ev-bad" : "" }, String(value)));
		return [
			h("div", { class: "ev-eyebrow" }, t("Edit callouts")),
			h("div", { class: "ev-name" }, t("Check the callouts")),
			h("div", { class: "ev-desc" }, t("Click a box to select it. Drag it to move it, and drag a handle to resize it. Drag the empty drawing to move around.")),
			h("div", { class: "ev-rows" }, row(t("Callouts"), counts.total), row(t("Not checked yet"), counts.unchecked), row(t("Number not on the BOM"), counts.unmatched, true), row(t("No number yet"), counts.empty, true)),
			unused.length > 0 &&
				h(
					"div",
					{ class: "ev-unused" },
					h("div", { class: "ev-eyebrow" }, t("BOM numbers with no callout")),
					h(
						"div",
						{ class: "ev-chips" },
						unused.slice(0, LISTED).map((number) => h("button", { type: "button", class: "btn btn-default btn-xs", title: t("Place callout {0}", number), onclick: () => setMode("add", number) }, number)),
						unused.length > LISTED && h("span", { class: "ev-more" }, t("and {0} more", unused.length - LISTED))
					)
				),
			h(
				"div",
				{ class: "ev-actions" },
				h("button", { type: "button", class: "btn btn-primary btn-sm", onclick: () => setMode("add") }, t("Add a callout")),
				store.get().some(toCheck) && h("button", { type: "button", class: "btn btn-default btn-sm", onclick: nextUnchecked }, t("Next unchecked"))
			),
		];
	}

	function selectedPanel(spot) {
		panelKey = spot.key;
		const number = h("input", { type: "text", class: "form-control input-sm", autocomplete: "off", spellcheck: "false" });
		number.addEventListener("change", () => setNumber(number.value));
		number.addEventListener("keydown", (event) => {
			if (event.key === "Enter") {
				event.preventDefault();
				number.blur();
				api.focus();
			} else if (event.key === "Escape") {
				number.value = selectedSpot()?.callout_number ?? "";
				number.blur();
				api.focus();
			}
		});
		const box = {};
		const boxFields = ["x", "y", "w", "h"].map((name) => {
			const input = h("input", { type: "number", class: "form-control input-sm", step: "0.1", min: "0" });
			input.addEventListener("change", () => {
				const value = Number(input.value);
				if (input.value.trim() !== "" && Number.isFinite(value)) setBox({ [name]: value });
				else fillSelected(selectedSpot());
			});
			input.addEventListener("keydown", (event) => event.key === "Enter" && input.blur());
			box[name] = input;
			return h("label", { class: "ev-label" }, { x: t("X"), y: t("Y"), w: t("Width"), h: t("Height") }[name], input);
		});
		const checked = h("input", { type: "checkbox" });
		checked.addEventListener("change", () => store.update(spot.key, { checked: checked.checked ? 1 : 0 }));
		fields = { number, box, checked, name: h("div", { class: "ev-name" }), note: h("div", { class: "ev-note" }), source: h("div", { class: "ev-source" }) };
		const nodes = [
			h("div", { class: "ev-eyebrow" }, t("Edit callout")),
			fields.name,
			fields.note,
			h("label", { class: "ev-label" }, t("Callout number"), number),
			h("div", { class: "ev-box" }, boxFields),
			h("label", { class: "ev-check" }, checked, h("span", {}, t("Checked: a person has looked at this callout and its box"))),
			h(
				"div",
				{ class: "ev-actions" },
				h("button", { type: "button", class: "btn btn-danger btn-sm", onclick: remove }, t("Delete callout")),
				h("button", { type: "button", class: "btn btn-default btn-sm", onclick: () => api.select(null) }, t("Whole drawing"))
			),
			fields.source,
		];
		fillSelected(spot);
		return nodes;
	}

	// Puts the spot's values in the panel's fields, leaving alone the field a person is typing in.
	function fillSelected(spot) {
		if (!fields || !spot) return;
		const put = (input, value) => {
			if (input !== document.activeElement) input.value = String(value ?? "");
		};
		put(fields.number, spot.callout_number);
		for (const name of ["x", "y", "w", "h"]) put(fields.box[name], spot[name]);
		fields.checked.checked = Boolean(spot.checked);
		const number = calloutKey(spot.callout_number);
		const lines = linesFor(known, number);
		const first = lines[0];
		fields.name.textContent = first ? first.item_name || first.item_code : noLineName(number);
		fields.note.className = `ev-note${first ? "" : " ev-warn"}`;
		fields.note.textContent = first ? t("BOM: {0}", lines.map((line) => line.item_code).join(", ")) : noLineNote(number);
		fields.source.textContent = spot.source ? t("Came from: {0}", spot.source) : "";
	}

	// What the panel says of a callout no BOM line has.
	function noLineName(number) {
		return number ? t("Not on the BOM") : t("No number yet");
	}

	function noLineNote(number) {
		if (!number) return t("Type the callout number. A callout with no number cannot be saved.");
		if (Object.keys(known).length) return t("No line of the BOM has the number {0}.", number);
		return t("The BOM has no callout numbers to match. Check Exploded View Settings.");
	}

	// ---- the tool row ----
	function syncTools() {
		if (!buttons) return;
		buttons.add.setAttribute("aria-pressed", String(mode === "add"));
		buttons.add.classList.toggle("btn-primary", mode === "add");
		buttons.add.classList.toggle("btn-default", mode !== "add");
		buttons.undo.disabled = !store.canUndo();
		buttons.redo.disabled = !store.canRedo();
	}

	function makeTools() {
		const tool = (label, onclick, extra = {}) => h("button", { type: "button", class: "btn btn-default btn-sm", title: label, onclick, ...extra }, label);
		buttons = {
			add: tool(t("Add callout"), () => setMode(mode === "add" ? "select" : "add"), { "aria-pressed": "false" }),
			undo: tool(t("Undo"), () => store.undo(), { title: t("Undo (Ctrl+Z)") }),
			redo: tool(t("Redo"), () => store.redo(), { title: t("Redo (Ctrl+Shift+Z)") }),
			save: tool(t("Save"), () => save?.(), { class: "btn btn-primary btn-sm", title: t("Save the record (Ctrl+S)") }),
		};
		api.toolbar.prepend(buttons.add, buttons.undo, buttons.redo, buttons.save);
	}

	// ---- the keys ----
	// Ctrl+Z undoes, Ctrl+Shift+Z and Ctrl+Y redo; any other Ctrl key is the page's.
	function undoKey(lower, shift) {
		if (lower !== "z" && lower !== "y") return false;
		if (lower === "y" || shift) store.redo();
		else store.undo();
		return true;
	}

	// The keys on the selected callout: Delete, and the arrows (ten times as far with Shift).
	function editKey(key, shift) {
		const step = shift ? NUDGE * 10 : NUDGE;
		const moves = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
		if (key === "Delete" || key === "Backspace") remove();
		else if (moves[key]) nudge(...api.paperMove(...moves[key]));
		else return false;
		return true;
	}

	// ---- the viewer calls these ----
	return {
		store,

		attach(viewer) {
			api = viewer;
			api.stage.classList.add("editable");
			handles = svg("g", { class: "ev-handles" }, api.layer);
			draft = svg("g", { class: "ev-drafts" }, api.layer);
			makeTools();
			unsubscribe = store.subscribe(refresh);
			decorate();
			syncTools();
		},

		/** The viewer will fill the side panel with this (a list of nodes) for the selected hotspot, or none. */
		panel(hotspot) {
			if (mode === "add") mode = "select";
			api.stage.classList.remove("adding");
			selectedKey = hotspot ? (store.get()[hotspot.index]?.key ?? null) : null;
			const spot = selectedSpot();
			syncTools();
			return (spot ? selectedPanel(spot) : overviewPanel()).filter((node) => node !== null && node !== undefined && node !== false);
		},

		selected() {
			decorate();
			drawHandles();
		},

		camera() {
			if (handles) drawHandles();
		},

		pointerdown(event, { point, hotspot }) {
			if (event.button > 0) return false;
			if (mode === "add") {
				gesture = { type: "add", start: point, moved: false, now: null };
				api.busy(true);
				return true;
			}
			const spot = selectedSpot();
			const handle = spot && handleAt(boxOf(spot), point, api.camera().k);
			if (handle) {
				gesture = { type: "resize", key: spot.key, handle, start: point, from: boxOf(spot), now: boxOf(spot), moved: false };
			} else if (hotspot) {
				const target = store.get()[hotspot.index];
				if (target.key !== selectedKey) api.select(hotspot, { fly: false });
				gesture = { type: "move", key: target.key, start: point, from: boxOf(target), now: boxOf(target), moved: false };
			} else {
				return false;
			}
			api.busy(true);
			return true;
		},

		pointermove(_event, { point }) {
			if (!gesture) return;
			const dx = point[0] - gesture.start[0];
			const dy = point[1] - gesture.start[1];
			if (!gesture.moved && Math.hypot(dx, dy) * api.camera().k < CLICK_PX) return;
			gesture.moved = true;
			if (gesture.type === "add") {
				gesture.now = boxFromPoints(gesture.start, point, api.page());
				return drawDraft(gesture.now);
			}
			gesture.now = gesture.type === "move" ? moveBox(gesture.from, dx, dy, api.page()) : resizeBox(gesture.from, gesture.handle, dx, dy, api.page());
			api.preview(hotspotOf(gesture.key), gesture.now);
			drawHandles();
		},

		pointerup(_event, { point, cancelled }) {
			const done = gesture;
			gesture = null;
			api.busy(false);
			if (!done) return;
			drawDraft(null);
			if (cancelled) {
				if (done.type !== "add") api.preview(hotspotOf(done.key), done.from);
				return drawHandles();
			}
			if (done.type === "add") {
				const number = armed;
				const placed = done.moved ? boxFromPoints(done.start, point, api.page()) : boxAround(done.start, typicalSize(store.get()), api.page());
				mode = "select";
				api.stage.classList.remove("adding");
				const spot = store.add({ ...placed, callout_number: number });
				selectIndex(store.get().indexOf(spot), { fly: false });
				if (!number) fields?.number.focus();
			} else if (done.moved) {
				store.update(done.key, { ...done.now, checked: 1 });
			} else {
				drawHandles();
			}
		},

		hover(point) {
			const spot = selectedSpot();
			const handle = spot && !gesture && mode === "select" ? handleAt(boxOf(spot), point, api.camera().k) : null;
			api.stage.style.cursor = handle ? CURSORS[handle] : "";
		},

		keydown(event) {
			const key = event.key;
			if ((event.ctrlKey || event.metaKey) && !event.altKey) return undoKey(key.toLowerCase(), event.shiftKey);
			if (key === "Escape" && mode === "add") {
				setMode("select");
				return true;
			}
			if (key === "a" && !event.shiftKey) {
				setMode("add");
				return true;
			}
			if (!selectedSpot()) return false;
			return editKey(key, event.shiftKey);
		},

		/** Takes new callouts and BOM lines, for after the form has saved: nothing is told to `onChange`, the history is
		 * forgotten and the selected callout stays selected by its place in the list. */
		reset(next, nextCallouts) {
			const at = selectedKey ? store.get().findIndex((spot) => spot.key === selectedKey) : -1;
			if (nextCallouts) known = nextCallouts;
			silent = true;
			selectedKey = at >= 0 ? (next[at]?.key ?? null) : null;
			panelKey = null;
			try {
				store.reset(next);
			} finally {
				silent = false;
			}
		},

		/** Takes new BOM lines by callout number (another BOM), and keeps the callouts and their history. */
		setCallouts(nextCallouts) {
			known = nextCallouts || {};
			if (!api) return;
			silent = true;
			try {
				refresh();
			} finally {
				silent = false;
			}
		},

		destroy() {
			unsubscribe();
			if (buttons) Object.values(buttons).forEach((button) => button.remove());
		},
	};
}
