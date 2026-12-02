// License: MIT
// The list under a tree field's box (a Link or a Table MultiSelect): what it shows, and what a click or a key does.
// `makePanel(control)` is what control.js calls once per field, on the first open. The rows' logic is tree.js; the drawing is
// TreePanel.vue; the calls are source.js.
//
// Every tree loads the same way: an open shows the top level (one page, with Show more), a group's rows load when it
// opens, and typed text always goes to the server's search. Each open reads the top level from the page's shared store,
// so it is new after any change to the tree.
import { createApp, markRaw, reactive } from "vue";
import { clear } from "../data/index.js";
import TreePanel from "./TreePanel.vue";
import { createSearcher, createSource } from "./source.js";
import { addChildren, flatten, indexRows, moveFocus, searchResult } from "./tree.js";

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
	// Counts the opens, so the answer of an earlier open is dropped.
	let opened = 0;
	let tree = null;
	const treeOpen = new Set();
	const loading = new Set();
	// The search on screen: `{index, open, matches}`, or null for the tree.
	let found = null;
	let keys = [];

	const view = () => (found ? { index: found.index, open: found.open } : { index: tree, open: treeOpen });

	function refresh() {
		if (!tree && !found) {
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
		const mine = ++opened;

		// The field's filters are read on each open: set_query may read the form, which may have changed.
		source = createSource({
			doctype: args.doctype,
			filters: args.filters ?? null,
			reference_doctype: args.reference_doctype || null,
		});
		tree = null;
		found = null;
		treeOpen.clear();
		state.status = "loading";
		refresh();

		return source.page("", 0).then(
			(answer) => {
				if (mine !== opened) return;

				tree = indexRows([]);
				addChildren(tree, null, answer.rows, answer.next ?? null);
				state.status = "ready";

				// A lone top row is only the tree's name ("All Item Groups"), so it starts open. Opened in the tree itself:
				// a search may be on screen already.
				const lone = tree.roots.length === 1 && tree.nodes.get(tree.roots[0]);
				if (lone?.has_children) {
					treeOpen.add(lone.name);
					loadPage(tree, lone.name, 0, true);
				}
				if (!state.focus && tree.nodes.has(state.selected)) state.focus = state.selected;
				refresh();
			},
			() => mine === opened && failed()
		);
	}

	const searcher = createSearcher({
		run: (text) => source.search(text),
		cancel: (text) => source.stopSearch(text),
		onResult: (text, rows) => {
			if (text !== state.text) return;

			state.status = "ready";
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

	function setText(text) {
		if (text === state.text) return;
		state.text = text;

		if (!text.trim()) {
			searcher.stop();
			found = null;
			state.searching = false;
			refresh();
			return;
		}
		if (!source) return;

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

		source.page(parent ?? "", from).then(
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

		// The new row shows on the next open, here and in every other field of this tree.
		if (key === "create") clear(state.doctype);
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

	// A table row's list goes outside the table, which hides what passes its edge, as the framework does with its own list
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
				state.selected = control.tree_selected();
				state.actions = markRaw(control.tree_actions());
				const args = control.get_search_args("");
				control.tree_filter_note(args.filters).then((note) => (state.note = note));
				start();
			}
			setText(text);
			refresh();
		},
		close,
		is_open: () => state.shown,
		key,
	};
}
