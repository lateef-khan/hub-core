// License: MIT
// Turns the grid of a Query Report into a part picker: tick boxes that survive a refresh, rows that load when
// opened, the "Picked" tray, and buttons that make an order from the picks.

import { Picks } from "./picks.js";
import { PartsGrid } from "./parts_grid.js";
import { Tray } from "./tray.js";
import { make_order } from "./add_to_table.js";

// The report's JS file turns the tick column on (`checkboxColumn` in `get_datatable_options`) and calls
// `after_datatable_render(datatable)` -> `controller.render(datatable)`. Calling `attach` again for the same report
// (the report runs `onload` on each refresh) returns the same picks and adds the buttons again.
//
// options.tray     show the tray (default true)
// options.orders   the DocTypes to add a "Make ..." button for
export function attach(report, options = {}) {
	const { tray = true, orders = [] } = options;
	let controller = report.parts_picker;
	if (!controller) {
		// `report` and its page are shared by every Query Report: the picker acts only while this report shows.
		const name = report.report_name;
		const active = () => {
			const route = frappe.get_route();
			return route[0] === "query-report" && route[1] === name;
		};
		const picks = new Picks();
		const grid = new PartsGrid({
			picks,
			get_filters: () => report.get_filter_values(),
			set_data: (rows) => {
				report.data = rows;
			},
		});
		controller = {
			picks,
			grid,
			tray: tray ? new Tray({ picks, parent: report.page.wrapper[0], active }) : null,
			render: (datatable) => grid.render(datatable),
		};
		report.parts_picker = controller;
		// Export asks the server for the rows again and keeps the rows by their place in the grid. The server sends
		// the whole tree (no "Loading..." rows), so the places no longer match: export all of it.
		const visible = report.get_validated_visible_indexes.bind(report);
		report.get_validated_visible_indexes = () => {
			const indexes = visible();
			return active() ? [] : indexes;
		};
		if (report.datatable) controller.render(report.datatable);
	}
	orders.forEach((doctype) => {
		report.page.add_inner_button(__("Make {0}", [__(doctype)]), () => make_order(doctype, controller.picks.list()));
	});
	return controller;
}
