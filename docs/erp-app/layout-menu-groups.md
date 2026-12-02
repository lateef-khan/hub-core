# Layout menu groups

A list's view menu has a **List** row, and under it the saved layouts of the list (the framework's List Filter records): Default,
Global Layouts, Your Layouts. The framework shows them as one flat list. Hub ERP can show some of them as a **submenu** instead,
for any DocType. An installed app lists the DocType in its `hooks.py` and gives a function that says which layouts belong
together.

Hub ERP uses it for the Sales Order list: each [fulfillment point](fulfillment-points.md)'s tabs are one submenu named
after the point, so "Ship queue: Awaiting payment" is **List > Ship queue > Awaiting payment**.

## Add a list

In your app's `hooks.py`:

```python
layout_menu_groups = {"Sales Order": "my_app.layouts.menu_groups"}
```

The function takes nothing and returns the groups, in menu order:

```python
def menu_groups() -> list[dict]:
	return [
		{
			"label": "Ship queue",
			"layouts": [
				{"name": "Ship queue: Awaiting payment", "label": "Awaiting payment"},
				{"name": "Ship queue: Ready", "label": "Ready"},
			],
		}
	]
```

- `label` is the submenu's row.
- A layout is a shared layout of the DocType (a List Filter with no user), by its `name` as the menu shows it, and the
  `label` its row shows inside the submenu.
- Say which layouts belong together from the records your app keeps. Do not work it out from the layouts' names.
- The submenu sits where its first layout was. A layout your function does not name, and every personal layout, stays
  where the framework puts it. The Default, Create Layout and Manage Layouts rows do not change.
- Two apps may list the same DocType. Their groups are put together in install order.

## How it works

- `extend_bootinfo` puts the listed DocTypes in the boot (`layout_menu_group_doctypes`), so a list of any other DocType is
  not touched and makes no request.
- `public/js/layout_menu_groups.js` wraps `frappe.views.ListViewSelect.prototype.get_layout_submenu`, the one framework
  function that gives the rows of the List submenu for both the list's own menu and the menu of another view. It asks
  `hub_erp.layout_menu.groups.layout_menu_groups` for the open DocType.
- That endpoint runs only the functions the hooks list for the DocType, after a read check on the DocType. It never runs a
  path the client sends.
- If the call fails, the menu stays as the framework builds it.
- After a framework upgrade, open a listed list's view menu > List and check that the submenu shows from the list and from
  another view.
