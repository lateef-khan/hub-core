// License: MIT
// The Sales Order list's layout menu shows each fulfillment point's tabs in one submenu named after the point
// ("Ship queue" with Awaiting payment, Ready, ...), with the stage as each row's label. Every other layout stays a row
// of Global Layouts or Your Layouts. Loaded by `app_include_js` (hooks.py). It patches Frappe at run time and changes
// no Frappe file.
//
// Which layouts are a point's tabs comes from the server (`shipping/layouts.py` `point_tab_groups`), by the layouts'
// filters, not from their names.
//
// One function is wrapped: `frappe.views.ListViewSelect.prototype.get_layout_submenu` (Frappe 16, public/js/frappe/list/
// list_view_select.js). It gives the rows of the List row's submenu, from the list's own layout menu
// (`ListFilterMenu.get_layout_menu_items`) when the list is open and from `get_cross_view_layout_items` from another
// view, so one wrapper covers both. The rows are groups ({group, options}) of rows ({label, onclick, selected}); the
// menu draws a row with a `submenu` as a row that opens a panel. When Frappe is upgraded, open the Sales Order list's
// view menu > List and check that the point shows as a submenu in both.
(() => {
	const SALES_ORDER = "Sales Order";
	const ListViewSelect = frappe.views?.ListViewSelect;
	if (!ListViewSelect) return;

	const original_get_layout_submenu = ListViewSelect.prototype.get_layout_submenu;

	ListViewSelect.prototype.get_layout_submenu = function (config) {
		const submenu = original_get_layout_submenu.call(this, config);
		if (this.doctype !== SALES_ORDER || typeof submenu !== "function") return submenu;

		return () =>
			Promise.all([submenu(), point_tab_groups()]).then(([items, groups]) => group_tabs(items, groups));
	};

	// A failed call leaves the menu flat, as Frappe builds it.
	function point_tab_groups() {
		return frappe.xcall("hub_erp.shipping.layouts.point_tab_groups").catch(() => []);
	}

	// The Global Layouts rows with each point's tabs moved into one submenu row, which sits where the point's first tab was.
	function group_tabs(items, groups) {
		const tabs = new Map();
		for (const { point, tabs: point_tabs } of groups || []) {
			for (const tab of point_tabs) {
				// Frappe's cross view menu translates a layout's name; the list's own menu does not.
				for (const label of [tab.name, __(tab.name)]) {
					if (!tabs.has(label)) tabs.set(label, { point, label: tab.label });
				}
			}
		}
		if (!tabs.size) return items;

		return items.map((item) =>
			item.group === __("Global Layouts")
				? { ...item, options: group_options(item.options, tabs) }
				: item,
		);
	}

	function group_options(options, tabs) {
		const submenus = new Map();
		const grouped = [];
		for (const option of options) {
			const tab = tabs.get(option.label);
			if (!tab) {
				grouped.push(option);
				continue;
			}

			if (!submenus.has(tab.point)) {
				const row = { label: tab.point, submenu: [] };
				submenus.set(tab.point, row);
				grouped.push(row);
			}
			submenus.get(tab.point).submenu.push({ ...option, label: tab.label });
		}

		return grouped;
	}
})();
