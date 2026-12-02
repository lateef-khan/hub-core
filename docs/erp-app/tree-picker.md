# Tree picker

Every Link field of a Desk form whose list is a tree (Warehouse, Item Group, Account, Cost Center, Territory, Task, and any
DocType that is a tree), and every Table MultiSelect field of a form whose child table links to a tree (a case's Issue Type),
shows that tree under its box, in place of the framework's flat list. A person sees where a row sits, opens a
group with its arrow, and picks a row (a group too) by its name. Typing searches the tree: the matches stay in their groups,
with the typed text marked.

Only the list changes. The field is still the framework's Link or Table MultiSelect control: the value, the check that the value
exists, the link title, `fetch_from`, `set_query`, "Create a new ..." and "Advanced Search" (the framework's "Select ..." pop-up) all
work as before. In a Table MultiSelect, a pick adds the row as a chip and empties the box, and a chip is removed as before.
There is no setting and no off switch.

## What a person sees

- The list opens when the box gets the focus, at the top level of the tree. A Link field's value has a check when its row is on
  screen.
- A tree with one top row ("All Item Groups") starts with that row open.
- A row shows its DocType's title after its name when the name does not hold it (a Task's subject after `TASK-2026-00002`).
- The list ends with the framework's rows, in its order: "Create a new <DocType>" (when the person may create one and the
  field is not "Only Select"), the link options another app adds (`frappe.ui.form.ControlLink.link_options`), and "Advanced
  Search". Above them is the framework's line that says which filters the field has.
- Keys: Up and Down move; Right opens a group (or moves into an open one); Left closes it (or moves to its group); Enter picks;
  Escape closes; Tab closes and leaves the field. While a search is on screen, Up and Down go from match to match.
- A group that the field's filters leave out (for example `is_group: 0` on a Stock Entry's warehouse) is shown grey: it is only
  a way down. A click on it opens it. A search puts the focus on the first match a person can pick.
- In a table row the list is drawn outside the table, as the framework does with its list (`frappe/public/js/frappe/form/grid_row.js`),
  so the table's edge does not cut it.

## Which fields

A Link field of a form (also a table row in a form) whose DocType is in the boot list `hub_tree_doctypes`, or a Table MultiSelect
field of a form whose child table's Link field (the first one, as the framework reads it) points at such a DocType. The boot list holds
every DocType that is a tree and not a child table (`tree_picker/boot.py`). A DocType is a tree when its own "Is Tree" is on, or when a DocType-level
Property Setter turns "Is Tree" on (Hub Core makes Issue Type a tree this way); a Property Setter that turns it off leaves the
DocType out. A DocType made a tree later shows from the next page load.

These keep the framework's flat list:

- A field whose `set_query` names a server method (`query`): only that method knows its rows. The ERP gives the Employee
  boxes one (`employee_query`), so they keep the framework's list.
- A filter box of a list view and the Filter pop-up: they are not part of a form.
- Every other field type (Dynamic Link, a Table MultiSelect whose child table does not link to a tree).

## Loading and search

One whitelisted call, `hub_erp.tree_picker.api.rows`, reads a level of the tree or a search, through the shared data module.
How the rows load, how typed text searches, and which rows a person may see: [Tree picker: loading and rights](tree-picker-loading.md).
The files, and the framework built-ins checked: [Tree picker: the code](tree-picker-code.md).
