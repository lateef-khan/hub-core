// License: MIT
// The tree picker's rows, with no page and no Vue: which rows a tree has, which are on screen, what a search shows, and
// where the arrow keys go. A row from the server (tree_picker/api.py) is `{name, parent, title, has_children, pickable}`,
// in the tree's own order; `title` is the DocType's title field (an Employee's name), or null.
//
// An index is `{nodes, roots, next}`: `nodes` maps a name to `{name, parent, has_children, pickable, children, loaded,
// next}`. `children` lists the names of the rows under it known so far; `loaded` says they are all known, or the first
// page of them. `next` is the server's `start` of the group's next page, or null when there is no more. The index's own
// `next` says the same of the top level.

export function indexRows(rows) {
	const nodes = new Map();
	const roots = [];

	for (const row of rows) nodes.set(row.name, { ...row, children: [], loaded: false, next: null });

	// A row whose parent is not in the rows (the user may not see that parent) is shown at the top.
	for (const node of nodes.values()) {
		const parent = node.parent && nodes.get(node.parent);
		if (parent) parent.children.push(node.name);
		else roots.push(node.name);
	}

	return { nodes, roots, next: null };
}

// Puts one page of a group's rows from the server under it (`parent` null: the top level). `next` is the server's start
// of the page after it, or null.
export function addChildren(index, parent, rows, next) {
	const group = parent === null ? null : index.nodes.get(parent);
	const list = group ? group.children : index.roots;

	for (const row of rows) {
		if (index.nodes.has(row.name)) continue;
		index.nodes.set(row.name, { ...row, children: [], loaded: false, next: null });
		list.push(row.name);
	}

	if (group) {
		group.loaded = true;
		group.next = next;
	} else index.next = next;
}

// The rows on screen, top to bottom. `open` and `loading` are sets of names. Each entry is a row (`kind` "row"), a
// Loading row, or a Show more row. `lines[i]` says whether the guide line of level `i` goes on below the row, and
// `last` whether the row is the last under its parent, which is what a row needs to draw the Tree's connector lines.
export function flatten(index, open, loading = new Set()) {
	const entries = [];

	const walk = (names, level, lines) => {
		names.forEach((name, i) => {
			const node = index.nodes.get(name);
			const last = i === names.length - 1;
			const isOpen = node.has_children && open.has(name);

			entries.push({ kind: "row", name, level, lines, last, open: isOpen, node });
			if (!isOpen) return;

			const below = lines.concat(!last);
			if (loading.has(name)) {
				entries.push({ kind: "loading", key: `loading:${name}`, level: level + 1, lines: below, last: true });
				return;
			}

			walk(node.children, level + 1, below);
			if (node.next != null) entries.push({ kind: "more", key: `more:${name}`, parent: name, level: level + 1, lines: below, last: true });
		});
	};

	walk(index.roots, 0, []);
	if (index.next != null) entries.push({ kind: "more", key: "more:", parent: null, level: 0, lines: [], last: true });
	return entries;
}

// The server's answer to a search: its matches (`match`, what the Link box's own search finds) and the groups above
// them. Those groups open; a matched group stays closed, and loads its rows when a person opens it.
export function searchResult(rows) {
	const index = indexRows(rows);
	const open = new Set();
	const matches = [];

	for (const node of index.nodes.values()) {
		if (node.match) matches.push(node.name);
		if (node.children.length) {
			node.loaded = true;
			open.add(node.name);
		}
	}

	return { index, open, matches };
}

// The key the Up (-1) or Down (1) arrow moves to, in `keys` (the rows a key can reach, then the action rows).
export function moveFocus(keys, focus, step) {
	const at = keys.indexOf(focus);
	if (at < 0) return keys[0] ?? null;

	return keys[Math.min(Math.max(at + step, 0), keys.length - 1)];
}
