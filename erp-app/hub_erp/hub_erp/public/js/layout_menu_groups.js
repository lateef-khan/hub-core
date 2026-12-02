// License: MIT
// Submenus in a list's layout menu, for any DocType an installed app lists in its `layout_menu_groups` hook (hooks.py,
// layout_menu/groups.py, docs/erp-app/layout-menu-groups.md). Hub Core lists Sales Order: each fulfillment point's tabs are one
// submenu named after the point ("Ship queue" with Awaiting payment, Ready, ...), with the stage as each row's label.
// Every other layout stays a row of Global Layouts or Your Layouts. Loaded by `app_include_js` (hooks.py). It patches
// the framework at run time and changes no framework file.
//
// The groups come from the server, from the records the listing app keeps, not from the layouts' names. A DocType no app
// lists is not touched and costs no request: the boot names the listed DocTypes (`frappe.boot.layout_menu_group_doctypes`).
//
// One function is wrapped: `frappe.views.ListViewSelect.prototype.get_layout_submenu` (the framework version 16, public/js/frappe/list/
// list_view_select.js). It gives the rows of the List row's submenu, from the list's own layout menu
// (`ListFilterMenu.get_layout_menu_items`) when the list is open and from `get_cross_view_layout_items` from another
// view, so one wrapper covers both. The rows are groups ({group, options}) of rows ({label, onclick, selected}); the
// menu draws a row with a `submenu` as a row that opens a panel. When the framework is upgraded, open the Sales Order list's
// view menu > List and check that the point shows as a submenu in both.
(() => {
	const ListViewSelect = frappe.views?.ListViewSelect;
	if (!ListViewSelect) return;

	const original_get_layout_submenu = ListViewSelect.prototype.get_layout_submenu;

	ListViewSelect.prototype.get_layout_submenu = function (config) {
		const submenu = original_get_layout_submenu.call(this, config);
		const listed = frappe.boot?.layout_menu_group_doctypes || [];
		if (!listed.includes(this.doctype) || typeof submenu !== "function") return submenu;

		return () =>
			Promise.all([submenu(), menu_groups(this.doctype)]).then(([items, groups]) =>
				group_layouts(items, groups),
			);
	};

	// A failed call leaves the menu flat, as the framework builds it.
	function menu_groups(doctype) {
		return hub_erp.data.read("List View Settings", "hub_erp.layout_menu.groups.layout_menu_groups", { doctype }).catch(() => []);
	}

	// The Global Layouts rows with each group's layouts moved into one submenu row, which sits where the group's first layout was.
	function group_layouts(items, groups) {
		const members = new Map();
		for (const { label: group, layouts } of groups || []) {
			for (const layout of layouts) {
				// The framework's cross view menu translates a layout's name; the list's own menu does not.
				for (const name of [layout.name, __(layout.name)]) {
					if (!members.has(name)) members.set(name, { group, label: layout.label });
				}
			}
		}
		if (!members.size) return items;

		return items.map((item) =>
			item.group === __("Global Layouts")
				? { ...item, options: group_options(item.options, members) }
				: item,
		);
	}

	function group_options(options, members) {
		const submenus = new Map();
		const grouped = [];
		for (const option of options) {
			const member = members.get(option.label);
			if (!member) {
				grouped.push(option);
				continue;
			}

			if (!submenus.has(member.group)) {
				const row = { label: member.group, submenu: [] };
				submenus.set(member.group, row);
				grouped.push(row);
			}
			submenus.get(member.group).submenu.push({ ...option, label: member.label });
		}

		return grouped;
	}
})();
