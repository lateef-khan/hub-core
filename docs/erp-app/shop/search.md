# Search (`shop/search.py`)

Webshop finds a part by `like %term%` on its code, name and long description, which reads the whole table
(`webshop/webshop/product_data_engine/query.py:200-221`). Two calls stand in for Webshop's
(`override_whitelisted_methods`): the listing page's `get_product_filter_data` and the search box's `search`. Each finds
the parts through the Item rule's index (the ERP's Item Search Index, see [Search](../search/items.md#items)), the code or the
name anywhere, from the third character. The listing hands the typed text to Webshop's own call as it came; the `ProductQuery`
that `shop/listing.py` installs turns it into one more filter, the Website Items whose Item the Item rule finds
(`shop/found_parts.py`), so Webshop lists them by ranking with its filters, prices and stock; the drop-down shows the first ten published ones by ranking, with Webshop's
category suggestions. A template, which the index leaves out, is found by the start of its code. When the index cannot answer, the Item table is read for the text. A part is no longer found by its long
description. Each puts the published part whose code is exactly the typed text first (ignoring case). On the first page of a plain search (no category, field or attribute filter) that
does not hold the part, it is added at the front and every hit stays, so that page may hold one more part than
its length. A later page of a plain search drops the part, since the first page shows it. The part goes through
Webshop's own query, so its price, stock and cart state look like the rest.

A company app must not override `erpnext.accounts.doctype.payment_request.payment_request.make_payment_request`,
`webshop.webshop.api.get_product_filter_data` or `webshop.templates.pages.product_search.search`. One that does
replaces this app's function, so its own must call this app's.
