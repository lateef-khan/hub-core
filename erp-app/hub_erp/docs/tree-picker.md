# Tree picker

Every Link field of a Desk form whose list is a tree (Warehouse, Item Group, Account, Cost Center, Territory, Task, and any
DocType with "Is Tree") shows that tree under its box, in place of Frappe's flat list. A person sees where a row sits, opens a
group with its arrow, and picks a row (a group too) by its name. Typing searches the tree: the matches stay in their groups,
with the typed text marked.

Only the list changes. The field is still Frappe's own Link control: the value, the check that the value exists, the link
title, `fetch_from`, `set_query`, "Create a new ..." and "Advanced Search" (Frappe's own "Select ..." pop-up) all work as before.
There is no setting and no off switch.

## What a person sees

- The list opens when the box gets the focus, and opens at the field's value: the groups above it are open, and the value has
  a check.
- A tree with one top row ("All Item Groups") starts with that row open.
- A row shows its DocType's title after its name when the name does not hold it (a Task's subject after `TASK-2026-00002`).
- The list ends with Frappe's own rows, in Frappe's order: "Create a new <DocType>" (when the person may create one and the
  field is not "Only Select"), the link options another app adds (`frappe.ui.form.ControlLink.link_options`), and "Advanced
  Search". Above them is Frappe's own line that says which filters the field has.
- Keys: Up and Down move; Right opens a group (or moves into an open one); Left closes it (or moves to its group); Enter picks;
  Escape closes; Tab closes and leaves the field. While a search is on screen, Up and Down go from match to match.
- A group that the field's filters leave out (for example `is_group: 0` on a Stock Entry's warehouse) is shown grey: it is only
  a way down. A click on it opens it. A search puts the focus on the first match a person can pick.
- In a table row the list is drawn outside the table, as Frappe does with its own list (`frappe/public/js/frappe/form/grid_row.js`),
  so the table's edge does not cut it.

## Which fields

A Link field of a form (also a table row in a form), whose DocType is in the boot list `hub_tree_doctypes` (every DocType with
"Is Tree" that is not a child table; `tree_picker/boot.py`). A DocType made a tree later shows from the next page load.

These keep Frappe's flat list:

- A field whose `set_query` names a server method (`query`): only that method knows its rows. ERPNext gives the Employee
  boxes one (`employee_query`), so they keep Frappe's list.
- A filter box of a list view and the Filter pop-up: they are not part of a form.
- Every field that is not a Link (Dynamic Link, Table MultiSelect).

## Small and big trees

One whitelisted call, `hub_erp.tree_picker.api.rows`, gives three answers:

| Tree | The first open | A search |
| --- | --- | --- |
| Up to 5,000 rows (`LOAD_WHOLE_LIMIT`) | The whole tree, in one call | In the page, with no call: the rows whose name or title holds the text |
| Bigger | One level at a time, 40 rows a page (`PAGE_LENGTH`), with a "Show more" row; a group's rows load when it opens | On the server: the first 50 rows (`SEARCH_LIMIT`) that the Link box's own search finds (Frappe's `search_widget`, or the app's that replaces it, Hub Core's search router: see [Search](search.md#one-door)), and the groups above them (the parent column, walked up). 150 ms after the last key; a search that a newer one replaces is cancelled |

The page keeps a whole tree for one minute per field and filter set (`source.js`). "Create a new ..." forgets it, so a new row
shows on the next open.

The list draws only the rows on screen (TanStack Virtual, through the shared `public/js/virtual_list/VirtualList.vue`), so a
tree of any size puts about 20 rows in the page.

## Filters and rights

- The field's `set_query` filters (and `get_query`) choose the rows a person can pick, as in Frappe's own list. A group above a
  kept row comes too, so the tree keeps its shape.
- A disabled row is not offered, unless the filters say `include_disabled`, as in Frappe's own list.
- Rows are read with `frappe.get_list`, with the form's DocType as `reference_doctype`, so a person sees only the rows their roles
  and user permissions let them see. A row whose group they may not see is shown at the top.
- Not followed: a field's "Ignore User Permissions". The tree always applies user permissions, so it may show fewer rows than
  Frappe's own list there. Advanced Search still finds the rest.

## The code

| File | Does |
| --- | --- |
| `tree_picker/boot.py` | The boot list `hub_tree_doctypes` (`boot_session` hook) |
| `tree_picker/api.py` | `rows`: the whole tree, one level, or a search, with the field's filters |
| `public/js/tree_picker.bundle.js` | Puts the control in place on every Desk page (`app_include_js`) |
| `public/js/tree_picker/control.js` | Wraps `frappe.ui.form.make_control` (as `phone_control.js` does) and subclasses Frappe's `ControlLink` |
| `public/js/tree_picker/panel.js` | The list's state: what a click or a key does |
| `public/js/tree_picker/TreePanel.vue` | The list: rows drawn in the look of frappe-ui's Tree, in Desk's colors |
| `public/js/tree_picker/tree.js` | The rows with no page: index, flatten, search, the keys |
| `public/js/tree_picker/source.js` | The calls: the one-minute keep, the 150 ms wait, the cancel |

## Built-ins checked

- **Frappe's Link control and its Awesomplete list**: a flat list of up to 10 rows; it has no tree and no way to draw one.
  The tree picker keeps the control and replaces only its list.
- **Frappe's Tree view** (`/app/<doctype>/view/tree`) and `frappe.desk.treeview.get_children`: a page, not a field, and
  `get_children` drops the field's filters. The picker uses neither.
- **Advanced Search** (`frappe.ui.form.LinkSelector`): a flat pop-up. Kept as is, as the list's last row.
- **frappe-ui's Tree**: a Vue part for frappe-ui pages, not the Desk, that draws every row. The rows copy its look; the window
  (TanStack Virtual) draws only the rows on screen.
