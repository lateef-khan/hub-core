// License: MIT
// The list under a tree Link field's box: what it shows, and what a click or a key does. `makePanel(control)` is what
// control.js calls once per field, on the first open. The rows' logic is tree.js; the drawing is TreePanel.vue.
import { createApp, markRaw, reactive } from "vue";
import TreePanel from "./TreePanel.vue";
import { createSearcher, createSource } from "./source.js";
import { addChildren, flatten, indexRows, moveFocus, searchIndex, searchResult } from "./tree.js";

const API = "/api/method/hub_erp.tree_picker.api.rows";

// A POST with no Desk dialog on a failure: the list says it could not load, and the box still takes typed text.
async function call(params, signal) {
	const response = await fetch(API, {
		method: "POST",
		headers: { Accept: "application/json", "Content-Type": "application/json", "X-Frappe-CSRF-Token": frappe.csrf_token || "" },
		credentials: "same-origin",
		body: JSON.stringify(params),
		signal,
	});
	if (!response.ok) throw new Error(`HTTP ${response.status}`);

	return (await response.json()).message;
}

export function makePanel(control) {
	const state = reactive({
		shown: false,
		doctype: control.get_options(),
		text: "",
		// "loading" (the first rows are on the way), "ready" or "failed".
		status: "loading",
		searching: false,
		entries: [],
		focus: null,
		selected: null,
		actions: [],
		note: null,
	});

	let source = null;
	let sourceKey = null;
	let tree = null;
	let complete = false;
	const treeOpen = new Set();
	const loading = new Set();
	// The search on screen: `{index, open, matches}`, or null for the tree.
	let found = null;
	let keys = [];

	const view = () => (found ? { index: found.index, open: found.open } : { index: tree, open: treeOpen });

	function refresh() {
		if (!tree) {
			state.entries = [];
			keys = state.actions.map((action) => action.key);
			return;
		}

		const { index, open } = view();
		const matches = new Set(found ? found.matches : []);
		const entries = flatten(index, open, loading).map((entry) => (entry.kind === "row" ? { ...entry, match: matches.has(entry.name) } : entry));

		state.entries = markRaw(entries);
		// While searching, the arrow keys go from match to match.
		const reachable = entries.filter((entry) => entry.kind === "row" && (!found || entry.match));
		keys = reachable.map((entry) => entry.name).concat(state.actions.map((action) => action.key));
	}

	const failed = () => {
		state.status = "failed";
		state.searching = false;
		refresh();
	};

	function start() {
		const args = control.get_search_args("");
		const params = { doctype: args.doctype, filters: args.filters ?? null, reference_doctype: args.reference_doctype || null };
		const key = JSON.stringify(params);

		// The same field may get other filters later (set_query reads the form): then the tree is read again.
		if (key === sourceKey && tree) {
			state.status = "ready";
			return Promise.resolve();
		}

		sourceKey = key;
		source = createSource(call, params);
		tree = null;
		found = null;
		treeOpen.clear();
		state.status = "loading";
		refresh();

		return source.start().then((answer) => {
			if (key !== sourceKey) return;

			complete = answer.complete;
			tree = indexRows(answer.rows, complete);
			tree.next = answer.next ?? null;
			state.status = "ready";

			// A lone top row is only the tree's name ("All Item Groups"), so it starts open.
			if (tree.roots.length === 1) toggle(tree.roots[0]);
			reveal(state.selected);
			if (state.text) setText(state.text, true);
			else refresh();
		}, failed);
	}

	// Opens the groups above the field's value, so the list opens where the value is.
	function reveal(name) {
		const node = name && tree.nodes.get(name);
		if (!node) return;

		for (let parent = node.parent && tree.nodes.get(node.parent); parent; parent = parent.parent && tree.nodes.get(parent.parent)) {
			treeOpen.add(parent.name);
		}
		state.focus = name;
	}

	const searcher = createSearcher({
		run: (text, signal) => source.search(text, signal),
		onResult: (text, rows) => {
			if (text !== state.text) return;

			if (tree) state.status = "ready";
			showFound(searchResult(rows));
			state.searching = false;
		},
		onError: failed,
	});

	function showFound(result) {
		found = result;
		refresh();
		// The first match a person can pick, before a group the filters leave out.
		const matched = state.entries.filter((entry) => entry.kind === "row" && entry.match);
		const first = matched.find((entry) => entry.node.pickable) || matched[0];
		state.focus = first ? first.name : null;
	}

	function setText(text, force = false) {
		if (text === state.text && !force) return;
		state.text = text;

		if (!text.trim()) {
			searcher.stop();
			found = null;
			state.searching = false;
			refresh();
			return;
		}
		if (!tree) return;

		// A whole tree is searched here; a big one on the server.
		if (complete) {
			showFound(searchIndex(tree, text));
			return;
		}
		state.searching = true;
		searcher.search(text);
	}

	function toggle(name) {
		const { index, open } = view();
		const node = index.nodes.get(name);
		if (!node?.has_children) return;

		if (open.has(name)) {
			open.delete(name);
			refresh();
			return;
		}
		open.add(name);
		if (!node.loaded) loadPage(index, name, 0, true);
		refresh();
	}

	function loadPage(index, parent, from, showLoading) {
		if (showLoading) loading.add(parent);

		source.children(parent ?? "", from).then(
			(answer) => {
				addChildren(index, parent, answer.rows, answer.next ?? null);
				loading.delete(parent);
				if (tree) state.status = "ready";
				refresh();
			},
			() => {
				loading.delete(parent);
				failed();
			},
		);
	}

	function more(parent) {
		const { index } = view();
		const next = parent === null ? index.next : index.nodes.get(parent).next;
		loadPage(index, parent, next, false);
	}

	function pick(name) {
		const node = view().index.nodes.get(name);
		if (!node) return;

		// A group the field's filters leave out is only a way down.
		if (!node.pickable) {
			toggle(name);
			state.focus = name;
			return;
		}
		control.pick_tree_value(name);
	}

	function runAction(key) {
		const action = state.actions.find((one) => one.key === key);
		if (!action) return;

		if (key === "create") {
			source?.forget();
			sourceKey = null;
		}
		close();
		action.run();
	}

	function close() {
		state.shown = false;
		searcher.stop();
		found = null;
		state.text = "";
		state.searching = false;
		state.focus = null;
	}

	const entryOf = (name) => state.entries.find((entry) => entry.kind === "row" && entry.name === name);

	function keyRight(focus, entry) {
		if (!entry?.node.has_children) return false;

		if (!entry.open) toggle(focus);
		else state.focus = moveFocus(keys, focus, 1);
		return true;
	}

	function keyLeft(focus, entry) {
		if (!entry) return false;

		if (entry.open) toggle(focus);
		else if (entry.node.parent && entryOf(entry.node.parent)) state.focus = entry.node.parent;
		return true;
	}

	function keyEnter(focus, entry) {
		if (!focus) return false;

		if (entry) pick(focus);
		else runAction(focus);
		return true;
	}

	// What a key in the box does while the list is open. Returns false for a key the list leaves to the box.
	function key(event) {
		const focus = state.focus;
		const entry = focus && entryOf(focus);

		switch (event.key) {
			case "ArrowDown":
			case "ArrowUp":
				state.focus = moveFocus(keys, focus, event.key === "ArrowDown" ? 1 : -1);
				return true;
			case "ArrowRight":
				return keyRight(focus, entry);
			case "ArrowLeft":
				return keyLeft(focus, entry);
			case "Enter":
				return keyEnter(focus, entry);
			case "Escape":
				close();
				return true;
			case "Tab":
				close();
				return false;
			default:
				return false;
		}
	}

	// A table row's list goes outside the table, which hides what passes its edge, as Frappe does with its own list
	// (grid_row.js): in the table's field, under the box.
	const host = document.createElement("div");
	const gridField = control.$input_area.closest(".grid-field")[0];
	(gridField || control.$input_area.find(".link-field")[0]).append(host);
	createApp(TreePanel, { state, toggle, pick, more, runAction }).mount(host);

	function place() {
		if (!gridField) return;

		const box = control.$input[0].getBoundingClientRect();
		const field = gridField.getBoundingClientRect();
		Object.assign(host.style, {
			position: "absolute",
			top: `${box.bottom - field.top}px`,
			left: `${box.left - field.left}px`,
			width: `${box.width}px`,
		});
	}

	return {
		open(text) {
			if (!state.shown) {
				place();
				state.shown = true;
				state.selected = control.value || null;
				state.actions = markRaw(control.tree_actions());
				const args = control.get_search_args("");
				control.tree_filter_note(args.filters).then((note) => (state.note = note));
				start().then(() => {
					if (!tree) return;

					reveal(state.selected);
					refresh();
				});
			}
			setText(text);
			refresh();
		},
		close,
		is_open: () => state.shown,
		key,
	};
}
