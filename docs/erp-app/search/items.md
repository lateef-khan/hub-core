# Items

An Item is found by its code or its name, anywhere in it, the middle of a word too, through the ERP's **Item Search Index**.
When the index cannot answer, the Item table is read for the page only (see below). The index is the ERP's (`erpnext/stock/doctype/item/item_search.py`): a SQLite FTS5 "trigram" index (it
cuts the text into pieces of three letters) of each Item's code, name, search fields and barcodes, kept in a file in the
site folder (`sites/<site>/item_search.db`). The sales and purchase lines' Item boxes read it through the system's Item search
(`erpnext.controllers.queries.item_query`); the router sends an Item box with no query of its own to the Item rule (see
[One door](who-asks.md#one-door)).

The index leaves out templates (`has_variants`) and disabled Items (the ERP's `ItemSearch` indexes only `disabled = 0` and
`has_variants = 0`). So the Item rule also finds them by their code from its start (`unindexed`, the primary key), never by
their name or the middle of a word, however many there are: the database finds them in the same read as the index's Items. Every Hub Core Item search (the Item Link boxes with no query, Item Explorer's Item box,
Register a serial, the BOM picker and the shop) gets them this way. A Link box leaves a disabled Item out unless its filters
hold `include_disabled`, as the framework's search does. An end-of-life Item is in the index and is found as any other.

- **Turned on by `search/indexes.py`** once a site, on the first install or migrate, whatever Global Defaults >
  "Enable Item Search Index" holds. The site default `hub_erp_item_search_index_on` records that it was, so a site that
  turns it off later keeps that choice.
- **Built in the background.** Turning it on starts the framework's build job (`build_index_in_background`, one job a site), and
  the framework's scheduler finishes a build that stopped, every three hours. The ERP measures about 20 minutes for 3 million Items.
  The ERP's hooks update it on every Item save and rename.
- **When the index cannot answer, the Item table is read for the page only.** It cannot answer before its first build is
  done, when it is off, or when the text is very common (25,000 Items or more hold it). Then the Item rule, as the ERP's
  Item box does, reads the Item table: the code from its start (the exact code first), the name from its start, then the
  text anywhere in the code or the name, in code order, each with the caller's filters and rights, and each stopping when the
  page is full. The first two read an index; the third reads rows in code order until the page is full, so it is the
  slowest and is reached only when the first two did not fill the page. Templates and disabled Items are found as any other
  Item, and a Link box leaves the disabled ones out as it does for the index.
  The callers that build their own query (Item Explorer's Item and Item Name boxes, Register a serial's Item list, the BOM
  picker and the shop, see the table below) hold `engine.index_names_query`: a sub-query of the Item names the index finds,
  or, when it cannot answer, the names of the Items whose fields hold the text. It reads the table inside their read,
  with their filters, order and page, so the fallback is the engine's alone and no list of names cuts a search short.
  The sales and purchase lines' Item boxes keep the system's old search ("contains", the whole table) until the index is built.
- **Three characters at least.** The index cannot answer a shorter text, and the table is not read for one either. Item
  Explorer's boxes filter nothing until the third character; the other searches find nothing.
- **One server.** The index is a file of the server that answers; Hub Core runs one, so every worker reads the same file.

| Search | What it finds |
| --- | --- |
| Item Explorer, the boxes under Item and Item Name (`item_explorer/items.py`) | the Items whose code, or name, holds the text: the index's Items read again with the text in that column, or the Item table's when the index cannot answer, with the page's filters and the user's rights (`get_list`) |
| Register a serial, the Item list (`service/registration.py` `registrable_items`) | the registrable Items whose code or name holds the text, with the user's Item permissions |
| The BOM picker (`item_explorer/boms.py` `search_boms`) | a BOM by the start of its number, or by its Item, whose code or name holds the text (the sub-query is put in the BOM query's SQL with its values bound). A month or a day (`2026-10`) is the start of Created |
| The shop's search (`shop/search.py`) | the published parts whose code or name holds the text, listed by Webshop with its filters, ranking, prices and stock, the part with the code typed first. The sub-query is one more filter of Webshop's `ProductQuery` on the Website Item's `item_code` (`shop/found_parts.py`, put there by `shop/listing.py`). A part is no longer found by its long description |
