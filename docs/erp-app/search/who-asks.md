# Who asks the engine

| Caller | What it is |
| --- | --- |
| A Link box | `search/link_query.py` `link_query`, through the router (see [One door](#one-door)) when the box names no `query` of its own. It shows the name, the title field and the search fields, and leaves a disabled document out unless the filters hold `include_disabled`, as the framework's search does. A box that names its own `query` keeps it and does not use the rule. |
| The Item searches | Item Explorer's Item and Item Name boxes, Register a serial's Item list, the BOM picker and the shop's search: each holds `engine.index_names_query` in its read, a sub-query of the Item names the rule's index finds (and the templates and disabled Items whose code starts with the text), or, when the index cannot answer, the Items whose code or name holds the text, read from the Item table. The database applies the caller's own filters, rights and page to the whole question, so the Item fallback is the engine's alone. See [Items](items.md#items). |
| The tree picker | `tree_picker/api.py` `rows` with typed text: the search that replaces the framework's `search_widget` (the router, see [One door](#one-door)), with the field's filters and the form's DocType, as the Link box's list asks it. The picker shows the first 50 rows it finds with the groups above them (see [Tree picker](../tree-picker.md#loading-and-search)). |
| Hub Core's screens | `search/api.py` `find` (whitelisted): the same rule, as dicts. Text shorter than the rule's `min_chars` finds nothing. At most 500 rows a call. |
| A list's one search box | `search/list_search.py` `find`: Global Search's words and the start of the id, then one step to the documents that the found ones point at; a phone number typed any way is asked as its stored national number. See [List search](list-search.md). |

## One door

Every Link box search goes through one door, `search/router.py`. A Link box asks the framework's `frappe.desk.search.search_link`
over HTTP, and the Advanced Search and Add Multiple dialogs ask `frappe.desk.search.search_widget`. hooks.py
`override_whitelisted_methods` sends both to the router. The router picks only the query the search runs, then hands the call
to the framework's function with every other argument as it came:

| The box | What its search runs |
| --- | --- |
| An Item box that names the system's Item search (`erpnext.controllers.queries.item_query`, the sales and purchase lines) | that search, unchanged |
| An Item box with no `query` of its own (Pricing Rule, Blanket Order, report filters and the like) | the Item rule (`link_query`), which reads the Item Search Index and also finds templates and disabled Items by the start of their code (see [Items](items.md#items)) |
| A box with its own `query` (the BOM, Packing Slip, Product Bundle, Quality Inspection and Serial and Batch Bundle Item boxes, or any other DocType's custom query) | its own query, unchanged |
| A box of a DocType with a rule and no `query` of its own | the rule (`link_query`) |
| Every other box, and the framework's check that a typed value is one the box allows (`for_link_validation`) | the framework's search, unchanged |

So a rule needs no `standard_queries` entry: the router finds it with `rule_of`. The router's signatures copy the framework's
(v16.54). The framework drops an argument the router does not name before it calls the router, so a new argument in a later framework
needs a line in `router.py`. A company app that also overrides `search_link` or `search_widget` replaces the router: the last
app's override wins.

## On a screen

Every search box waits for the same pause and shows only the newest answer, so a slow answer to an old text never replaces
a newer one. Each box asks the server through the shared data module (see [Getting data](../frappe-ui-pages/getting-data.md#getting-data)): a
Desk or shop search is a read whose key starts with the DocType it searches, so a saved change to that DocType clears the kept
answers. A website page's search (Field Service, the contractor's money pages) goes through `call` and keeps nothing.

| Where | What it uses |
| --- | --- |
| A Desk script (the serial picker, a list's one search box, the shop's finished-good box) | `hub_erp.search.box` in `public/js/search/search_box.js`: it asks 300 ms after the last key, at once on Enter, and only when the text has the rule's fewest characters (`hub_erp.search.min_chars(doctype)`, from the boot, `search/boot.py`); a list's box asks from 3 (`list_min_chars`). |
| A Hub Core page (Field Service, the contractor's money pages) | `useSearch` in `frontend/src/shared/use_search.js`: the text is kept in the address (`q`) 300 ms after the last key. `newest()` drops an answer to a search the person has left. |
| The boxes under an explorer's column headings (Item Explorer, Contractor Explorer) | `columnTexts` in `public/js/explorer_grid/column_filters.js`: every box's text goes to the server a moment after the last key, at once on Enter. |
