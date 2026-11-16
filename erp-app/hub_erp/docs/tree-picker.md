# Tree picker

Every Link field of a Desk form whose list is a tree (Warehouse, Item Group, Account, Cost Center, Territory, Task, and any
DocType that is a tree) shows that tree under its box, in place of Frappe's flat list. A person sees where a row sits, opens a
group with its arrow, and picks a row (a group too) by its name. Typing searches the tree: the matches stay in their groups,
with the typed text marked.

Only the list changes. The field is still Frappe's own Link control: the value, the check that the value exists, the link
title, `fetch_from`, `set_query`, "Create a new ..." and "Advanced Search" (Frappe's own "Select ..." pop-up) all work as before.
There is no setting and no off switch.

## What a person sees

- The list opens when the box gets the focus, at the top level of the tree. The field's value has a check when its row is on
  screen.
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

A Link field of a form (also a table row in a form), whose DocType is in the boot list `hub_tree_doctypes` (every DocType that is a
tree and not a child table; `tree_picker/boot.py`). A DocType is a tree when its own "Is Tree" is on, or when a DocType-level
Property Setter turns "Is Tree" on (Hub Core makes Issue Type a tree this way); a Property Setter that turns it off leaves the
DocType out. A DocType made a tree later shows from the next page load.

These keep Frappe's flat list:

- A field whose `set_query` names a server method (`query`): only that method knows its rows. ERPNext gives the Employee
  boxes one (`employee_query`), so they keep Frappe's list.
- A filter box of a list view and the Filter pop-up: they are not part of a form.
- Every field that is not a Link (Dynamic Link, Table MultiSelect).

## Loading and search

Every tree loads the same way, whatever its size. One whitelisted call, `hub_erp.tree_picker.api.rows`, gives two answers:

- **A level.** Opening the box reads the top level; opening a group reads the rows right under it. A page is 40 rows
  (`PAGE_LENGTH`) and ends with a "Show more" row while the server has more. The server says where the next page starts
  (`next`): after the rows it read, not the rows it sent, as the field's filters may leave some out.
- **A search.** Typed text always goes to the server, 150 ms after the last key; a search that a newer one replaces is stopped.
  The server asks the search engine, the same search as the Link box's own list (Frappe's `search_widget`, or the app's that
  replaces it, Hub Core's search router: see [Search](search.md#one-door)), for its first 50 rows (`SEARCH_LIMIT`), and sends
  them with the groups above them (the parent column, walked up). The groups open; the matches are marked.

Every call goes through the shared data module (`public/js/data/`, see [Getting data](frappe-ui-pages.md#getting-data)), with
the tree's DocType as the first part of its key:

- The answers are kept in the page's one store. A page of a level is trusted for one minute (`PAGE_KEEP_MS`), so a form with
  three Warehouse fields with the same filters reads the top level once.
- A save of the tree's DocType anywhere (Frappe's `list_update`) clears its answers, and so does "Create a new ..." from the list,
  so the next open shows the change. Each open reads the top level again from the store.
- The calls are silent: a failure shows in the list ("Could not load the list"), not in a Frappe dialog, and the next call that
  works clears it.

The list draws only the rows on screen (TanStack Virtual, through the shared `public/js/virtual_list/VirtualList.vue`).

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
| `tree_picker/api.py` | `rows`: one level or a search, with the field's filters |
| `public/js/tree_picker.bundle.js` | Puts the control in place on every Desk page (`app_include_js`) |
| `public/js/tree_picker/control.js` | Wraps `frappe.ui.form.make_control` (as `phone_control.js` does) and subclasses Frappe's `ControlLink` |
| `public/js/tree_picker/panel.js` | The list's state: what a click or a key does |
| `public/js/tree_picker/TreePanel.vue` | The list: rows drawn in the look of frappe-ui's Tree, in Desk's colors |
| `public/js/tree_picker/tree.js` | The rows with no page: index, flatten, a search's answer, the keys |
| `public/js/tree_picker/source.js` | The calls, through the shared data module, and the 150 ms wait before a search |

## Built-ins checked

- **Frappe's Link control and its Awesomplete list**: a flat list of up to 10 rows; it has no tree and no way to draw one.
  The tree picker keeps the control and replaces only its list.
- **Frappe's Tree view** (`/app/<doctype>/view/tree`) and `frappe.desk.treeview.get_children`: a page, not a field, and
  `get_children` drops the field's filters. The picker uses neither.
- **Advanced Search** (`frappe.ui.form.LinkSelector`): a flat pop-up. Kept as is, as the list's last row.
- **frappe-ui's Tree**: a Vue part for frappe-ui pages, not the Desk, that draws every row. The rows copy its look; the window
  (TanStack Virtual) draws only the rows on screen.
