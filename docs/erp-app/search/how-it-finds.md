# How a search finds

`engine.find(doctype, text, filters, start, page_len)` asks each part of the DocType's rule in turn. Each part reads an index:

1. **The number** (the document's name): exact first, then from its start (`name LIKE 'text%'`, the primary key). A number
   that is exactly the text sorts before every longer number that starts with it.
2. **Indexed fields** (`fields_prefix`), each from its start, such as a Task's `serial_no`.
3. **Words** (`words`), through Global Search: the start of each word of a name, an email, a document number, and the rest of
   what the DocType puts in Global Search.
4. **Links** (`linked`): a Link field that points at a document the linked DocType's rule finds, such as a Task by its
   customer's name.
5. **Through a linking record** (`through`): see [Through a linking record](linking-record.md#through-a-linking-record), such as a Purchase
   Order by the Task its accepted Assignment Offer points at.
6. **An outside index** (`index`): an index that finds the text anywhere in a value, such as the ERP's Item Search Index
   (see [Items](items.md#items)). Its answer is read again with the text: the name that is exactly the text first, then the names
   that start with it, then the rest. The documents the index leaves out (`unindexed`) are found by the start of their name.
   When the index cannot answer, the table is read for the page only (see [Items](items.md#items)).

The rows are joined in that order, each document once, and the page asked for is cut from them.

## One query, no fixed list

Each part is a condition on the DocType's table, and a part that needs another table (the words in Global Search, the
linked documents, a linking record) holds it as a **sub-query**: `name IN (SELECT ...)`. The caller's own read
(`frappe.get_list`, with the caller's filters, rights and page) runs the whole question in one query, so no part reads a
list of names first and no list can cut a search short. `engine.parts_of` makes the conditions; `engine.condition_of` joins
them into one for a caller that reads with its order and page (the desk user's money search).

The sub-query is the framework's: a `Criterion` of the query builder in the read's `filters` (`filters=[..., table["name"].isin(query)]`),
and `query` is another read with `run=False` (`frappe.get_list(..., run=False)`), which gives the query instead of its rows with
the caller's rights in it. The other built-in ways do not fit: a `[doctype, field, "in", names]` filter needs the names
read first, which is the list this removes (`in` does not take a query); a `link_field.target_field` filter joins one field of
the linked table, so it cannot hold the linked DocType's whole rule (words, an index, its links) or its rights; and
`or_filters` ands a `Criterion` instead of oring it (framework 16.54), so the parts are joined with `|` before they go in.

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
caller's filters. A linked document is read with the caller's rights too. A server caller that has scoped
its read, such as the contractor portal, may read through `get_all` (`ignore_permissions=True`); a screen never can.
