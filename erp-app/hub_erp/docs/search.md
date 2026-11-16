# Search

Hub Core finds documents in one place, `hub_erp/search/`. A **search rule** says how one DocType is found. One engine reads
every rule, and every search box that has a rule asks that engine. To make a search faster, change its rule.

## How a search finds

`engine.find(doctype, text, filters, start, page_len)` asks each part of the DocType's rule in turn. Each part reads an index:

1. **The number** (the document's name): exact first, then from its start (`name LIKE 'text%'`, the primary key). A number
   that is exactly the text sorts before every longer number that starts with it.
2. **Indexed fields** (`fields_prefix`), each from its start, such as a Task's `serial_no`.
3. **Words** (`words`), through Global Search: the start of each word of a name, an email, a document number, and the rest of
   what the DocType puts in Global Search.
4. **Links** (`linked`): a Link field that points at a document the linked DocType's own rule finds, such as a Task by its
   customer's name.
5. **Through a linking record** (`through`): see [Through a linking record](#through-a-linking-record), such as a Purchase
   Order by the Task its accepted Assignment Offer points at.
6. **An outside index** (`index`): an index that finds the text anywhere in a value, such as ERPNext's Item Search Index
   (see [Items](#items)). Its answer is read again with the text: the name that is exactly the text first, then the names
   that start with it, then the rest. The documents the index leaves out (`unindexed`) are found by the start of their name.
   When the index cannot answer, the table is read for the page only (see [Items](#items)).

The rows are joined in that order, each document once, and the page asked for is cut from them.

### One query, no fixed list

Each part is a condition on the DocType's own table, and a part that needs another table (the words in Global Search, the
linked documents, a linking record) holds it as a **sub-query**: `name IN (SELECT ...)`. The caller's own read
(`frappe.get_list`, with the caller's filters, rights and page) runs the whole question in one query, so no part reads a
list of names first and no list can cut a search short. `engine.parts_of` makes the conditions; `engine.condition_of` joins
them into one for a caller that reads with its own order and page (the desk user's money search).

The sub-query is Frappe's own: a `Criterion` of the query builder in the read's `filters` (`filters=[..., table["name"].isin(query)]`),
and `query` is another read with `run=False` (`frappe.get_list(..., run=False)`), which gives the query instead of its rows with
the caller's rights already in it. The other built-in ways do not fit: a `[doctype, field, "in", names]` filter needs the names
read first, which is the list this removes (`in` does not take a query); a `link_field.target_field` filter joins one field of
the linked table, so it cannot hold the linked DocType's whole rule (words, an index, its own links) or its rights; and
`or_filters` ands a `Criterion` instead of oring it (Frappe 16.54), so the parts are joined with `|` before they go in.

What a search does not do:

- **It never matches the middle of a value**, except through an outside index (`index`, the Item rule). `85-JA` does not
  find `F85-JA-0001`. MariaDB's indexes cannot read the middle of a value, so a "contains" search (`LIKE '%text%'`) reads
  the whole table. Type a number from its first character.
- **A word is found by its start.** `alv` finds "Jane Alvarez"; `varez` does not. Global Search holds the words of four letters
  or more (MariaDB's `ft_min_word_len`) and not the words of MyISAM's built-in stopword list (`best`, `next`, `well`, ...;
  `search/stopwords.py`). So a shorter word or a stopword of the text is left out of the question: `best electronics`
  asks for `electronics`, and `next day delivery` asks for `delivery` (when every word is left out, the longest is asked,
  as the start of a word). Every word left in must start a word of the document's Global Search text, in one value or in
  several: the index is the only check, and it does not read a hit again. So the words of the labels
  (`Customer Name : Jane`) match too, `customer` finds every Customer, and `jane example` finds a Jane with an `example`
  email on another line. Global Search is filled up to 15 minutes after a save, so a new document is found by its number
  at once and by its words a little later.
- **A typed `%`, `_` or `\` is matched as typed**, not as a wildcard (`shared/like.py`).

Every read is the caller's own (`frappe.get_list`): role permissions, User Permissions, `permission_query_conditions`, and the
caller's filters. A linked document is read with the caller's rights too. A server caller that has already scoped
its read, such as the contractor portal, may read through `get_all` (`ignore_permissions=True`); a screen never can.

## Who asks the engine

| Caller | What it is |
| --- | --- |
| A Link box | `search/link_query.py` `link_query`, through the router (see [One door](#one-door)) when the box names no `query` of its own. It shows the name, the title field and the search fields, and leaves a disabled document out unless the filters hold `include_disabled`, as Frappe's own search does. A box that names its own `query` keeps it and does not use the rule. |
| The Item searches | Item Explorer's Item and Item Name boxes, Register a serial's Item list, the BOM picker and the shop's search: each holds `engine.index_names_query` in its own read, a sub-query of the Item names the rule's index finds (and the templates and disabled Items whose code starts with the text), or, when the index cannot answer, the Items whose code or name holds the text, read from the Item table. The database applies the caller's own filters, rights and page to the whole question, so the Item fallback is the engine's alone. See [Items](#items). |
| The tree picker | `tree_picker/api.py` `rows` with typed text: the search that replaces Frappe's `search_widget` (the router, see [One door](#one-door)), with the field's filters and the form's DocType, as the Link box's own list asks it. The picker shows the first 50 rows it finds with the groups above them (see [Tree picker](tree-picker.md#loading-and-search)). |
| Hub Core's screens | `search/api.py` `find` (whitelisted): the same rule, as dicts. Text shorter than the rule's `min_chars` finds nothing. At most 500 rows a call. |
| The Customer list's search box | `service/customer_360.find`: the Customer rule's number and words, a phone number (`customers_by_phone`), and the numbers of the documents that name a customer. |

## One door

Every Link box search goes through one door, `search/router.py`. A Link box asks Frappe's `frappe.desk.search.search_link`
over HTTP, and the Advanced Search and Add Multiple dialogs ask `frappe.desk.search.search_widget`. hooks.py
`override_whitelisted_methods` sends both to the router. The router picks only the query the search runs, then hands the call
to Frappe's own function with every other argument as it came:

| The box | What its search runs |
| --- | --- |
| An Item box that names the system's Item search (`erpnext.controllers.queries.item_query`, the sales and purchase lines) | that search, unchanged |
| An Item box with no `query` of its own (Pricing Rule, Blanket Order, report filters and the like) | the Item rule (`link_query`), which reads the Item Search Index and also finds templates and disabled Items by the start of their code (see [Items](#items)) |
| A box with its own `query` (the BOM, Packing Slip, Product Bundle, Quality Inspection and Serial and Batch Bundle Item boxes, or any other DocType's custom query) | its own query, unchanged |
| A box of a DocType with a rule and no `query` of its own | the rule (`link_query`) |
| Every other box, and Frappe's check that a typed value is one the box allows (`for_link_validation`) | Frappe's own search, unchanged |

So a rule needs no `standard_queries` entry: the router finds it with `rule_of`. The router's signatures copy Frappe's
(v16.54). Frappe drops an argument the router does not name before it calls the router, so a new argument in a later Frappe
needs a line in `router.py`. A company app that also overrides `search_link` or `search_widget` replaces the router: the last
app's override wins.

## On a screen

Every search box waits for the same pause and shows only the newest answer, so a slow answer to an old text never replaces
a newer one. Each box asks the server through the shared data module (see [Getting data](frappe-ui-pages.md#getting-data)): a
Desk or shop search is a read whose key starts with the DocType it searches, so a saved change to that DocType clears the kept
answers. A website page's search (Field Service, the contractor's money pages) goes through `call` and keeps nothing.

| Where | What it uses |
| --- | --- |
| A Desk script (the serial picker, the Customer list's search box, the shop's finished-good box) | `hub_erp.search.box` in `public/js/search/search_box.js`: it asks 300 ms after the last key, at once on Enter, and only when the text has the rule's fewest characters (`hub_erp.search.min_chars(doctype)`, from the boot, `search/boot.py`). |
| A Hub Core page (Field Service, the contractor's money pages) | `useSearch` in `frontend/src/shared/use_search.js`: the text is kept in the address (`q`) 300 ms after the last key. `newest()` drops an answer to a search the person has left. |
| The boxes under an explorer's column headings (Item Explorer, Contractor Explorer) | `columnTexts` in `public/js/explorer_grid/column_filters.js`: every box's text goes to the server a moment after the last key, at once on Enter. |

## The rules

| DocType | Number | Fields from their start | Words | Fewest characters |
| --- | --- | --- | --- | --- |
| Serial No | yes | – | – | 1 |
| Customer | yes | `customer_name` | yes | 2 |
| Issue | yes | `customer` | yes | 1 |
| Warranty Claim | yes | `customer`, `serial_no` | yes | 1 |
| RMA | yes | `customer` | yes | 1 |
| Sales Order | yes | `customer` | yes | 1 |
| Delivery Note | yes | `customer` | yes | 1 |
| Sales Invoice | yes | `customer` | yes | 1 |
| Task | yes | `serial_no`, `customer`, `warranty_claim` | yes | 1 |
| Warranty Coverage | yes | `serial_no` | – | 1 |
| Item | – | – | – | 3, through ERPNext's Item Search Index (`index`, on `name` and `item_name`), or the Item table read for the page when the index cannot answer; templates and disabled Items by the start of their code |

A Task is also found by its customer's name: its `customer` points at a Customer that the Customer rule finds (`linked`, however
many customers that is). Field Service, the contractor portal's job lists and the contractor's money pages search
visits by this rule. The contractor's orders and invoices are found by the start of their number (`engine.number_filter`).

Each field named has an index: ERPNext's own, or one `search/indexes.py` makes. A Serial No is not found by its model or its
customer: those are shown under the number (its search fields), not searched. A Warranty Coverage is not found by its customer
or its coverage item for the same reason; its `serial_no` and `customer` have an index in the DocType itself.

A small table that does not grow with use (Supplier, Warehouse, Assignment Rule) needs no rule: Frappe's own search reads it in
a few milliseconds. A rule is added where a measurement shows a cost, or where the table grows with use.

## Items

An Item is found by its code or its name, anywhere in it, the middle of a word too, through **ERPNext's Item Search Index**.
When the index cannot answer, the Item table is read for the page only (see below). The index is ERPNext's own (`erpnext/stock/doctype/item/item_search.py`): a SQLite FTS5 "trigram" index (it
cuts the text into pieces of three letters) of each Item's code, name, search fields and barcodes, kept in a file in the
site folder (`sites/<site>/item_search.db`). The sales and purchase lines' Item boxes read it through the system's Item search
(`erpnext.controllers.queries.item_query`); the router sends an Item box with no query of its own to the Item rule (see
[One door](#one-door)).

The index leaves out templates (`has_variants`) and disabled Items (ERPNext's `ItemSearch` indexes only `disabled = 0` and
`has_variants = 0`). So the Item rule also finds them by their code from its start (`unindexed`, the primary key), never by
their name or the middle of a word, however many there are: the database finds them in the same read as the index's Items. Every Hub Core Item search (the Item Link boxes with no query, Item Explorer's Item box,
Register a serial, the BOM picker and the shop) gets them this way. A Link box leaves a disabled Item out unless its filters
hold `include_disabled`, as Frappe's own search does. An end-of-life Item is in the index and is found as any other.

- **Turned on by `search/indexes.py`** once a site, on the first install or migrate, whatever Global Defaults >
  "Enable Item Search Index" holds. The site default `hub_erp_item_search_index_on` records that it was, so a site that
  turns it off later keeps that choice.
- **Built in the background.** Turning it on starts Frappe's build job (`build_index_in_background`, one job a site), and
  Frappe's scheduler finishes a build that stopped, every three hours. ERPNext measures about 20 minutes for 3 million Items.
  ERPNext's hooks update it on every Item save and rename.
- **When the index cannot answer, the Item table is read for the page only.** It cannot answer before its first build is
  done, when it is off, or when the text is very common (25,000 Items or more hold it). Then the Item rule, as ERPNext's own
  Item box does, reads the Item table: the code from its start (the exact code first), the name from its start, then the
  text anywhere in the code or the name, in code order, each with the caller's filters and rights, and each stopping when the
  page is full. The first two read an index; the third reads rows in code order until the page is full, so it is the
  slowest and is reached only when the first two did not fill the page. Templates and disabled Items are found as any other
  Item, and a Link box leaves the disabled ones out as it does for the index.
  The callers that build their own query (Item Explorer's Item and Item Name boxes, Register a serial's Item list, the BOM
  picker and the shop, see the table below) hold `engine.index_names_query`: a sub-query of the Item names the index finds,
  or, when it cannot answer, the names of the Items whose fields hold the text. It reads the table inside their own read,
  with their own filters, order and page, so the fallback is the engine's alone and no list of names cuts a search short.
  The sales and purchase lines' Item boxes keep the system's old search ("contains", the whole table) until the index is built.
- **Three characters at least.** The index cannot answer a shorter text, and the table is not read for one either. Item
  Explorer's boxes filter nothing until the third character; the other searches find nothing.
- **One server.** The index is a file of the server that answers; Hub Core runs one, so every worker reads the same file.

| Search | What it finds |
| --- | --- |
| Item Explorer, the boxes under Item and Item Name (`item_explorer/items.py`) | the Items whose code, or name, holds the text: the index's Items read again with the text in that column, or the Item table's when the index cannot answer, with the page's own filters and the user's rights (`get_list`) |
| Register a serial, the Item list (`service/registration.py` `registrable_items`) | the registrable Items whose code or name holds the text, with the user's Item permissions |
| The BOM picker (`item_explorer/boms.py` `search_boms`) | a BOM by the start of its number, or by its Item, whose code or name holds the text (the sub-query is put in the BOM query's SQL with its values bound). A month or a day (`2026-10`) is the start of Created |
| The shop's search (`shop/search.py`) | the published parts whose code or name holds the text, listed by Webshop with its own filters, ranking, prices and stock, the part with the code typed first. The sub-query is one more filter of Webshop's `ProductQuery` on the Website Item's `item_code` (`shop/found_parts.py`, put there by `shop/listing.py`). A part is no longer found by its long description |

## Through a linking record

A document can be found by a record that ties it to another document: an Assignment Offer holds a Purchase Order in
`purchase_order` and a Task in `reference_name`. `SearchRule.through` is a tuple of `Through` (`search/rule.py`): the linking
`record` DocType, its `field` that holds this document's name, its `linked_field` that holds the name of a `linked` document,
and the `(field, value)` pairs the record must hold (`where`). The document is found when such a record holds its name and the
name of a document that the linked DocType's own rule finds, in one query:

```sql
purchase_order.name IN (SELECT purchase_order FROM `tabAssignment Offer`
    WHERE status = 'Accepted' AND ... AND reference_name IN (<the Task rule's names>))
```

The linked documents are read with the caller's rights, as for `linked`; the linking record is read past rights, as it only
ties the two documents, and the documents keep theirs. The record's `field` and `linked_field` need an index.

Hub Core uses it for a desk user's money search (`service/contractors/money.py` `ORDERS_BY_JOB`, [contractor money](service/contractor-money.md)):
a Purchase Order through the Task its accepted Assignment Offer points at. That rule is not in `HUB_CORE_RULES`: a rule there would
also serve every Purchase Order Link box, which has its own search. A caller that reads with its own order and page takes
`engine.condition_of(doctype, text, rule)` and puts it in its read's filters.

## Searches outside the rules

A few searches read a small table, or match a value inside a list, and have no rule. Each escapes the text typed with
`shared/like.py`, so a `%` or `_` is matched as typed:

| Search | Where |
| --- | --- |
| The Contractor Explorer's Assignment Rule filter (Frappe's search checks, `validate_and_sanitize_search_inputs`, too) | `service/contractors/api.py` `rule_query` |
| The Installation Note lines of a serial | `service/installation.py` `latest_note` |

## Indexes

`search/indexes.py` makes the indexes the rules and Hub Core's lookups read, on every install and migrate. It makes what is
missing and leaves the rest.

| Index | How | Read by |
| --- | --- | --- |
| Serial No `customer` | Property Setter (`search_index`) | a customer's units, the Customer list's search |
| Contact Phone `phone` | Property Setter (`search_index`) | a whole phone number in the Customer list's search |
| Task `serial_no`, Task `customer` | Property Setter (`search_index`) | the Task rule |
| ERPNext's Item Search Index | Global Defaults > "Enable Item Search Index", turned on once a site; a later choice is kept | the Item rule, and ERPNext's own Item boxes |

Each is a Property Setter, as Customize Form's "Index" makes one, for a field of another app and for a Custom Field Hub Core
adds alike, so Frappe keeps the index when it syncs the table. A site whose Customize Form already has one for it, on or off,
keeps its choice.

## Add a DocType

1. Check that it needs one: a table that grows with use, or a search that a measurement shows is slow.
2. Pick the parts. A number or a code: `number`. A field to find by from its start: `fields_prefix`, and make sure it has an
   index. Names, emails and other words: `words`, and make sure the DocType is in Global Search (`global_search_doctypes`
   and the fields' "In Global Search").
3. For a stock or Hub Core DocType, add the rule to `HUB_CORE_RULES` in `search/rules.py`, and the index it needs to
   `search/indexes.py`. The router gives the DocType's Link boxes to the rule (see [One door](#one-door)).
4. For a company DocType, the company app adds the rule through its own hook:

```python
# acme_custom/search.py
from hub_erp.search.rule import SearchRule


def rules():
	return [SearchRule("Bike", fields_prefix=("frame_number",), words=True)]


# acme_custom/hooks.py
hub_erp_search_rules = ["acme_custom.search.rules"]
```

A company rule for a DocType that Hub Core has a rule for replaces Hub Core's.

## Timings

Measured on a production site in November 2026 (MariaDB 11.8, 468,537 Serial Nos, 563 Customers), each the best of two or three runs.

| Search | Before | With the rule |
| --- | --- | --- |
| A Serial No box, "Pick a serial" | 4.9 to 5.5 s: every field contains the text, sorted by relevance, the whole table read from disk | 0.8 to 2.0 ms: the number from its start, the primary key |
| The Customer list's search box | 16 to 40 ms | the same parts, now from the engine |
| A Warranty Coverage box (54,460 coverages) | 78 to 90 ms: every search field contains the text | not measured: the number and the serial from their start, both on an index |
| The Item searches (31,000 Items): Item Explorer, Register a serial, the BOM picker | 16 to 112 ms: the code and the name contain the text, the whole table | not measured: the Item Search Index, then the Items it gives on the primary key |
| Ctrl+K (Global Search) | 10 to 240 ms | – |

The empty tables of that site (Task, Issue, Warranty Claim, RMA, the orders) were not timed. Their cost grows with use, which a
rule keeps on an index.

The database's memory cache matters as much as the indexes: a read that no index serves goes to disk when the table does not
fit in it. The template gives MariaDB 1 GB (`ERPNEXT_DB_BUFFER_POOL_SIZE`).
