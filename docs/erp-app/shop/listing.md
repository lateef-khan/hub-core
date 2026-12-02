# The product list's speed (`shop/listing.py`)

Webshop's listing call (`webshop.webshop.api.get_product_filter_data`, which `shop/search.py` runs) builds a page
with `ProductQuery` (`webshop/webshop/product_data_engine/query.py`). On a shop of about 9,000 published parts the
call took about 2.4 seconds for the first page, for two reasons:

- **The count.** `query_items` reads the name of every part the filters take, from the page's start to the end, and
  counts them in Python: about 9,000 rows for the first page, about 1.7 of the 2.4 seconds. A later page reads fewer rows,
  so the last page took 0.7 seconds.
- **The parts.** `add_display_details` works out each of the page's 24 parts on its own: Webshop's
  `get_product_info_for_website` (the party and the price list, the price, the stock, the UOMs), then the "in stock"
  mark (the stock again), then the wishlist. About 13 queries for each part, about 0.5 seconds for a page.

The Item Explorer has neither: it counts its rows with one `count`, and it reads the stock, prices and pictures of a
page in one query for each, for all the rows of the page at once.

`hooks.py` runs `shop.listing.install` in `before_request` and `before_job`. It puts a subclass of `ProductQuery`
where Webshop's listing call makes one, with those two steps changed and nothing else:

- The count is `count(*)` over Webshop's own query (the same filters, order and start), so the database counts the
  same rows and sends one.
- The party and the price list are read once for the page, in Webshop's order, and each part gets the ERP's
  `get_price` with them, as `get_product_info_for_website` gives it. The list uses only the price of that answer, so
  its stock and UOMs are no longer read. The price stays the ERP's, part by part: a Pricing Rule may be for one part,
  its group or its brand.
- The "in stock" mark is one query for the page for each Website Warehouse, over the Bins of the warehouse and, for a
  group, of every warehouse under it (as [Stock in a group warehouse](group-stock.md)).
  A part on back order is not in stock; a part that is not a stock item is in stock, or with a warehouse gets
  Webshop's own answer (a product bundle's parts). The wishlist is one query.
- A search term filters by the parts the Item rule finds (`shop/found_parts.py`), in place of Webshop's `like %term%` on four
  fields: one more row in `filters`, so the page, the count and the other filters, a picked finished good too, stay Webshop's.

The parts, their order, their prices, the marks and the count are Webshop's. A page of 24 parts runs about 100
queries instead of about 320, and the count sends one row instead of about 9,000. `shop/__tests__/test_live_listing.py`
runs Webshop's listing call with both queries on a test site and checks the answers are the same.
