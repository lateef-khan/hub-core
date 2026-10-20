// License: MIT
// PartsGrid drives one Frappe DataTable that shows parts as a tree:
//
// - On-demand rows. The server sends a "Loading..." row under each row that can open, after any rows already under
//   it. A click on that row's arrow fetches what is under it (`get_children`) and swaps it in for the "Loading..."
//   row. DataTable has no event for opening a node, and draws an arrow only when child rows exist, so the grid
//   listens for the click itself.
// - Open and closed nodes are kept, by row key, when the rows are swapped.
// - Ticks are kept by part, in `Picks`. DataTable keeps a tick by row number and does not clear it when rows are
//   swapped (`datatable.refresh`), so after any refresh a tick would sit on a different part. After each render
//   the grid sets every tick from the picks.
//
// It uses DataTable's inner parts (`datamanager.rows`, `rowmanager.checkMap`, `columnmanager`): they are not a public
// API. Keep them in this file, and check it after a Frappe update.

import { make_pick, PLACEHOLDER } from "./picks.js";

const CHILDREN_METHOD = "hub_erp.parts_explorer.api.get_children";
// The row fields the server needs to find what is under a node.
const NODE_FIELDS = ["key", "kind", "item_code", "indent", "bom", "stock_qty"];

export class PartsGrid {
	// picks         Picks
	// get_filters   () => the filters of the grid, as the server's filter bar
	// set_data      (rows) => tell the host the rows changed (the report keeps them in `report.data`)
	constructor({ picks, get_filters, set_data }) {
		this.picks = picks;
		this.get_filters = get_filters;
		this.set_data = set_data || (() => {});
		this.datatable = null;
		this.loading = new Set();
		this.generation = 0;
		this.syncing = false;
		this.clicking = false;
		this.header_click = false;
		picks.on((change) => change.type !== "qty" && this.sync_ticks());
	}

	get data() {
		return this.datatable.datamanager.data;
	}

	// Call it after the host has drawn rows in `datatable`, for the first time and after each server refresh.
	render(datatable) {
		if (this.datatable !== datatable) this.bind(datatable);
		this.generation++;
		this.loading.clear();
		this.forget_filtered_rows();
		if (this.close_unloaded()) datatable.rowmanager.refreshRows();
		this.sync_ticks();
		this.load_shown();
	}

	bind(datatable) {
		this.datatable = datatable;
		datatable.on("onCheckRow", (row) => this.on_check(row));
		// Capture phase, so the arrow of a node that is not loaded is ours before DataTable opens it.
		datatable.bodyScrollable.addEventListener("click", (event) => this.on_toggle(event), true);
		datatable.wrapper.addEventListener("click", (event) => this.on_click(event), true);
		// "Expand all" and "Set level" of the report open every node; a node that is not loaded stays closed.
		const rows = datatable.rowmanager;
		for (const name of ["expandAllNodes", "setTreeDepth"]) {
			const original = rows[name].bind(rows);
			rows[name] = (...args) => {
				original(...args);
				if (this.close_unloaded()) rows.refreshRows();
			};
		}
	}

	// `datatable.refresh` empties the column filter boxes but keeps the row numbers the last filter showed, and "tick
	// all" ticks those. After new rows are drawn, no filter is on until `applyFilter` runs again.
	forget_filtered_rows() {
		this.datatable.datamanager._filteredRows = undefined;
	}

	// A node is not loaded while its only child is a "Loading..." row: it stays closed until it is opened.
	is_unloaded(row_index) {
		const next = this.data[row_index + 1];
		return !!next && next.kind === PLACEHOLDER && next.parent_key === this.data[row_index].key;
	}

	unloaded_keys() {
		return new Set(this.data.filter((_row, index) => this.is_unloaded(index)).map((row) => row.key));
	}

	// In an exploded tree a node already shows its sub-BOM rows, and its "Loading..." row (its alternatives) comes
	// after them. The node stays open, so those alternatives load at once.
	load_shown() {
		const keys = this.data
			.filter((row, index) => row.kind === PLACEHOLDER && this.data[index - 1].key !== row.parent_key)
			.map((row) => row.parent_key);
		return this.load(keys, false);
	}

	// Closes each node whose children are still a "Loading..." row. True when it closed one.
	close_unloaded() {
		const unloaded = this.unloaded_keys();
		let changed = false;
		for (const row of this.datatable.datamanager.rows) {
			if (row.meta.isLeaf === false && !row.meta.isTreeNodeClose && unloaded.has(this.data[row.meta.rowIndex].key)) {
				row.meta.isTreeNodeClose = true;
				changed = true;
			}
		}
		return changed;
	}

	// --- on-demand rows

	on_toggle(event) {
		const toggle = event.target.closest && event.target.closest(".dt-tree-node__toggle");
		if (!toggle) return;
		const cell = toggle.closest(".dt-cell");
		if (!cell || !cell.classList.contains("dt-cell--tree-close")) return;
		const index = Number(cell.dataset.rowIndex);
		if (!this.is_unloaded(index)) return;
		event.stopPropagation();
		this.load([this.data[index].key], true);
	}

	// Fetches what is under each node of `keys`, and puts it in place of the node's "Loading..." row, in one redraw.
	// `open`: open those nodes.
	load(keys, open) {
		keys = keys.filter((key) => !this.loading.has(key));
		if (!keys.length) return Promise.resolve();
		keys.forEach((key) => this.loading.add(key));
		const generation = this.generation;
		const filters = JSON.stringify(this.get_filters());
		const placeholder_at = (rows, key) => rows.findIndex((row) => row.kind === PLACEHOLDER && row.parent_key === key);
		const calls = keys.map((key) => {
			const node = this.data.find((row) => row.key === key);
			const placeholder = this.data[placeholder_at(this.data, key)];
			const args = {
				node: JSON.stringify(Object.fromEntries(NODE_FIELDS.map((field) => [field, node[field]]))),
				filters,
				alternatives_only: placeholder.alternatives_only ? 1 : 0,
			};
			return frappe.xcall(CHILDREN_METHOD, args);
		});
		return Promise.all(calls)
			.then((results) => {
				// The host may have drawn new rows, with other filters, while the calls ran.
				if (generation !== this.generation) return;
				let rows = this.data;
				const loaded = [];
				keys.forEach((key, index) => {
					const at = placeholder_at(rows, key);
					if (at < 0) return;
					rows = [...rows.slice(0, at), ...results[index], ...rows.slice(at + 1)];
					loaded.push(key);
				});
				if (loaded.length) this.replace(rows, open ? loaded : []);
			})
			.finally(() => generation === this.generation && keys.forEach((key) => this.loading.delete(key)));
	}

	// Redraws the table with `rows`, keeping what the user has set: open nodes, column filters, column widths,
	// scroll. `open` is the keys of the nodes to open.
	replace(rows, open = []) {
		const datatable = this.datatable;
		const manager = datatable.datamanager;
		const columns = datatable.columnmanager;
		const closed = new Map();
		for (const row of manager.rows) {
			if (row.meta.isLeaf === false) closed.set(manager.data[row.meta.rowIndex].key, row.meta.isTreeNodeClose);
		}
		open.forEach((key) => closed.set(key, false));
		const filters = columns.getAppliedFilters();
		const filter_shown = columns.isFilterShown;
		const widths = new Map(manager.getColumns().map((column) => [column.id, column.width]));
		const scroll = datatable.bodyScrollable.scrollTop;

		this.set_data(rows);
		this.syncing = true;
		try {
			datatable.refresh(
				rows,
				datatable.options.columns.map((column) => ({
					...column,
					width: widths.get(column.id || column.name) || column.width,
				}))
			);
			this.forget_filtered_rows();
			const unloaded = this.unloaded_keys();
			for (const row of manager.rows) {
				if (row.meta.isLeaf !== false) continue;
				const key = manager.data[row.meta.rowIndex].key;
				row.meta.isTreeNodeClose = closed.has(key) ? closed.get(key) : unloaded.has(key);
			}
			datatable.rowmanager.refreshRows();
			if (filter_shown) columns.toggleFilter(true);
			if (Object.keys(filters).length) {
				for (const [column, value] of Object.entries(filters)) {
					const input = datatable.header.querySelector(`.dt-filter[data-col-index="${column}"]`);
					if (input) input.value = value;
				}
				columns.applyFilter(filters);
			}
		} finally {
			this.syncing = false;
		}
		datatable.bodyScrollable.scrollTop = scroll;
		this.sync_ticks();
	}

	// --- ticks

	// Whether the click now being handled is on a tick box, and on the header's. DataTable calls `onCheckRow` when it
	// redraws rows too (`highlightCheckedRows`); only a click on a tick box is the user picking.
	on_click(event) {
		const box = event.target.closest && event.target.closest('.dt-cell--col-0 [type="checkbox"]');
		if (!box) return;
		this.clicking = true;
		this.header_click = !!box.closest(".dt-row-header");
		setTimeout(() => {
			this.clicking = false;
			this.header_click = false;
		}, 0);
	}

	on_check(row) {
		if (this.syncing || !this.clicking) return;
		if (this.header_click) {
			// DataTable fires once for each filtered row, then once with no row.
			if (!row) this.on_check_all();
			return;
		}
		if (!row) return;
		const index = row.meta.rowIndex;
		const part = this.data[index];
		const ticked = this.datatable.rowmanager.checkMap[index] === 1;
		if (part.kind !== PLACEHOLDER) {
			if (ticked) this.pick(part);
			else this.picks.remove(part.item_code);
		}
		// A tick on a "Loading..." row is undone here, and so is a part that shows on two rows.
		this.sync_ticks();
	}

	// The tick box in the header: every row now ticked is picked, or, when it was cleared, every row is unpicked.
	on_check_all() {
		const checked = this.datatable.header.querySelector('.dt-cell--col-0 [type="checkbox"]').checked;
		const rows = this.datatable.rowmanager.checkMap;
		this.data.forEach((part, index) => {
			if (part.kind === PLACEHOLDER) return;
			if (!checked) this.picks.remove(part.item_code);
			else if (rows[index] === 1) this.pick(part);
		});
		this.sync_ticks();
	}

	pick(part) {
		const parent = part.parent_key ? this.data.find((row) => row.key === part.parent_key) : null;
		this.picks.add(make_pick(part, parent));
	}

	// Ticks every row whose part is picked, and no other. Redraws the tick boxes that show.
	sync_ticks() {
		if (!this.datatable) return;
		const rows = this.datatable.rowmanager;
		this.syncing = true;
		try {
			rows.checkMap = [];
			this.data.forEach((part, index) => {
				if (part.kind !== PLACEHOLDER && this.picks.has(part.item_code)) rows.checkMap[index] = 1;
			});
			this.datatable.bodyScrollable.querySelectorAll(".dt-row[data-row-index]").forEach((element) => {
				const box = element.querySelector('.dt-cell--col-0 [type="checkbox"]');
				if (box) box.checked = rows.checkMap[Number(element.dataset.rowIndex)] === 1;
			});
			rows.highlightAll(false);
			rows.highlightCheckedRows();
			// The header's box shows "all ticked" and nothing else.
			const header = this.datatable.header.querySelector('.dt-cell--col-0 [type="checkbox"]');
			if (header) {
				const parts = this.data.filter((part) => part.kind !== PLACEHOLDER);
				header.checked = parts.length > 0 && parts.every((part) => this.picks.has(part.item_code));
			}
		} finally {
			this.syncing = false;
		}
	}
}
