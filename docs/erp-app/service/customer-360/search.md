# The Customer list's search

- **The Customer list has the one search box of every list** ([List search](../../search/list-search.md)). It finds a customer by its own words
  and the start of its id, and through every document that points at it: a serial no, a Sales Order, an Issue, a Contact and the rest that Global
  Search Settings turn on. Each row says what found it.
- **Hub Core adds a phone number to it.** `hooks.py` names `service/customer_360.customers_by_phone` in `hub_erp_list_search_parts`, so the box
  also finds the customers of a phone number typed any way. Each customer comes with the Contact that holds the number, or the digits when the
  Customer holds them.
  - **A phone number** (`customers_by_phone`): every number is stored in one form, `+1-5125550142`, in the phone rows of a Contact ([Phone numbers](../../phone.md)),
    so the phone part reads one column, `Contact Phone.phone`.
    - **A whole number**, typed any way (`(512) 555-0142`, `5125550142`, `+15125550142`; with no country code it is read in the country of System Settings), is an exact match
      on that column, which has an index (`search/indexes.py`). The Contacts found give every Customer that links to them (Dynamic Link, `link_doctype` Customer), read
      with the caller's rights, so a number on a contact that is not the primary one, in a contact's second row, or on a contact of two customers, finds those customers. A
      number that has an extension (`+1-5125550142,204`) is found by the number without it. The match reads the table, not Global Search, so a contact saved a moment ago is found at once.
    - **The start of a number**, four digits or more (`512555`, `(512) 555`), is read through Global Search, in the Customers (their `mobile_no`) and the Contacts (every row of their
      phone table, `service/desk/search.py`). **The middle and the end of a number are not found**: `0142` finds nothing, as an index cannot read the end of a value. Type the number from
      its start.
- **The index is up to 15 minutes late.** The framework writes a saved record into Global Search from a queue that a scheduler job empties every 15 minutes. So
  for up to 15 minutes after a save, a new or changed Customer or Contact is not found by the words of its name or its email, nor by the start of a number. A whole number
  is not read from the index, so it is found at once. Names and emails have no such fallback.
- **The index.** The ERP has no index on Serial No `customer`, so each question "which units does this customer own" read the whole table (about 470,000 rows on a big shop: a few seconds for the
  summary). `search/indexes.py` makes the index as a Property Setter (`search_index`, as Customize Form makes it) on every install and migrate, and brings the column up to it.
  A site whose Customize Form has a Property Setter for it, on or off, keeps it.
