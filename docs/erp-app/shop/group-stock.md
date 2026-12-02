# Stock in a group warehouse (`shop/group_stock.py`)

For a group warehouse, Webshop reads the stock of each warehouse under the group with its own query
(`webshop/webshop/utils/product.py` `get_web_item_qty_in_stock`), and the product list does that twice for each part:
once for the price and stock, once for the "in stock" mark (`webshop/templates/pages/wishlist.py`
`get_stock_availability`). With a group of about 2,000 bin locations that was about 4,080 queries for each part, and the
first page of 24 parts ran past the 120-second time-out, so the list stayed empty. `hooks.py` runs
`shop.group_stock.install` in `before_request` and `before_job`. It wraps both Webshop functions so that a group
warehouse is read in one query for each, over every warehouse inside the group in the warehouse tree (the group
included, as the ERP's `get_child_warehouses`). The sales UOM's conversion factor and the expired batches are taken
into account as Webshop does. A warehouse that is not a group goes to Webshop's own function, unchanged.
The product list reads the "in stock" mark of a whole page at once now ([The product list's speed](listing.md)), and reads Webshop's stock
function only for a product bundle's parts.
