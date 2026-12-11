# The Customer list's search

- **The Customer list has the one search box of every list** ([List search](../../search/list-search.md)). It finds a customer by its own words
  and the start of its id, and through every document that points at it: a serial no, a Sales Order, an Issue, a Contact and the rest that Global
  Search Settings turn on. Each row says what found it.
- **A phone number** typed any way finds the customers of the Contacts that hold it, through each Contact's links, as
  [List search](../../search/list-search.md#a-phone-number) says. The Chatwoot tab types the number as Chatwoot sends it
  (`+15125550142`). A new or changed number shows within 15 minutes, when Global Search syncs.
- **The index.** The ERP has no index on Serial No `customer`, so each question "which units does this customer own" read the whole table (about 470,000 rows on a big shop: a few seconds for the
  summary). `search/indexes.py` makes the index as a Property Setter (`search_index`, as Customize Form makes it) on every install and migrate, and brings the column up to it.
  A site whose Customize Form has a Property Setter for it, on or off, keeps it.
