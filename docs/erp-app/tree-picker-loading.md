# Tree picker: loading, search and rights

How the [tree picker](tree-picker.md) reads its rows, and which rows a person may see.

## Loading and search

Every tree loads the same way, whatever its size. One whitelisted call, `hub_erp.tree_picker.api.rows`, gives two answers:

- **A level.** Opening the box reads the top level; opening a group reads the rows right under it. A page is 40 rows
  (`PAGE_LENGTH`) and ends with a "Show more" row while the server has more. The server says where the next page starts
  (`next`): after the rows it read, not the rows it sent, as the field's filters may leave some out.
- **A search.** Typed text always goes to the server, 150 ms after the last key; a search that a newer one replaces is stopped.
  The server asks the search engine, the same search as the Link box's own list (the framework's `search_widget`, or the app's that
  replaces it, Hub Core's search router: see [Search](search/who-asks.md#one-door)), for its first 50 rows (`SEARCH_LIMIT`), and sends
  them with the groups above them (the parent column, walked up). The groups open; the matches are marked.

Every call goes through the shared data module (`public/js/data/`, see [Getting data](frappe-ui-pages/getting-data.md#getting-data)), with
the tree's DocType as the first part of its key:

- The answers are kept in the page's one store. A page of a level is trusted for one minute (`PAGE_KEEP_MS`), so a form with
  three Warehouse fields with the same filters reads the top level once.
- A save of the tree's DocType anywhere (the framework's `list_update`) clears its answers, and so does "Create a new ..." from the list,
  so the next open shows the change. Each open reads the top level again from the store.
- The calls are silent: a failure shows in the list ("Could not load the list"), not in a framework dialog, and the next call that
  works clears it.

The list draws only the rows on screen (TanStack Virtual, through the shared `public/js/virtual_list/VirtualList.vue`).

## Filters and rights

- The field's `set_query` filters (and `get_query`) choose the rows a person can pick, as in the framework's list. A group above a
  kept row comes too, so the tree keeps its shape.
- A disabled row is not offered, unless the filters say `include_disabled`, as in the framework's list.
- Rows are read with `frappe.get_list`, with the form's DocType as `reference_doctype`, so a person sees only the rows their roles
  and user permissions let them see. A row whose group they may not see is shown at the top.
- Not followed: a field's "Ignore User Permissions". The tree always applies user permissions, so it may show fewer rows than
  the framework's list there. Advanced Search still finds the rest.

