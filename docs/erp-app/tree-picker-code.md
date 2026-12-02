# Tree picker: the code

The files of the [tree picker](tree-picker.md), and the framework built-ins checked before it was made.

## The code

| File | Does |
| --- | --- |
| `tree_picker/boot.py` | The boot list `hub_tree_doctypes` (`boot_session` hook) |
| `tree_picker/api.py` | `rows`: one level or a search, with the field's filters |
| `public/js/tree_picker.bundle.js` | Puts the control in place on every Desk page (`app_include_js`) |
| `public/js/tree_picker/control.js` | Wraps `frappe.ui.form.make_control` (as `phone_control.js` does) and subclasses the framework's `ControlLink` (a Link field) or `ControlTableMultiSelect` (a Table MultiSelect) |
| `public/js/tree_picker/panel.js` | The list's state: what a click or a key does |
| `public/js/tree_picker/TreePanel.vue` | The list: rows drawn in the look of frappe-ui's Tree, in Desk's colors |
| `public/js/tree_picker/tree.js` | The rows with no page: index, flatten, a search's answer, the keys |
| `public/js/tree_picker/source.js` | The calls, through the shared data module, and the 150 ms wait before a search |

## Built-ins checked

- **The framework's Link control and its Awesomplete list**: a flat list of up to 10 rows; it has no tree and no way to draw one.
  The tree picker keeps the control and replaces only its list.
- **The framework's Tree view** (`/app/<doctype>/view/tree`) and `frappe.desk.treeview.get_children`: a page, not a field, and
  `get_children` drops the field's filters. The picker uses neither.
- **Advanced Search** (`frappe.ui.form.LinkSelector`): a flat pop-up. Kept as is, as the list's last row.
- **frappe-ui's Tree**: a Vue part for frappe-ui pages, not the Desk, that draws every row. The rows copy its look; the window
  (TanStack Virtual) draws only the rows on screen.
