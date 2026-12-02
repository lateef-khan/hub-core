# How the finished good filter works

- **A finished good** is an Item that passes the filters and has a default, active, submitted BOM. The filters say what a
  finished good is, because a BOM does not: a parent part (a sub-assembly) has a BOM too. With no filters, every Item that has
  such a BOM is a finished good. **A part fits a finished good** when it is a line of that BOM. Nothing is copied and no job runs: the BOMs are read when a visitor ticks a finished good, so a BOM submitted a
  moment ago counts at once. Only the default BOM counts, so an older version kept as history adds no part.
  A part that is not published as a Website Item is not in the list, as in Webshop's own.
- **The call.** `get_product_filter_data` (`shop/search.py`, which stands in for Webshop's) first turns the ticked
  finished goods into `field_filters.item_code` (the parts that fit), then runs Webshop's own query, so its paging,
  price, stock and cart state stay Webshop's. A pick with no part on it lists nothing. With the finished good filter on,
  it adds `total_count`, the parts the whole search has, which the page shows as "1-24 of 193 parts". A pick of more than 100 finished goods reads
  the first 100.
- **Whitelisted, guest allowed** (the shop is public): `get_finished_good_nodes(path, query, start)` (one level, or a page
  of finished goods, or a find across the whole tree), `get_finished_good_names(codes)` (the chips) and
  `get_finished_goods_for_part(item_code, start)` (the "Fits N finished goods" list on a part's page, each a link that ticks that
  finished good; a finished good whose BOM holds the part on two lines counts once). The field names come from the Levels and filters of the settings page, and the framework checks the filters; every value is a bound parameter.
- **Indexes.** Finished good to parts uses BOM `item`, then BOM Item `parent`. Part to finished goods uses BOM Item `item_code`,
  then the BOM. The one new index is BOM Item (`parent`, `item_code`), which holds the part code so the read stays inside the index (`shop/indexes.py`, with the Website Item index of the list). Measured on a large catalog (about 30,000 Items, 700 finished goods, 100,000 BOM lines): 0.7 ms for
  the parts of one finished good, 13 ms for 50.
- **Multi-level BOMs** are not followed: a part counts only when it is a line of the finished good's own BOM. A company with
  sub-assemblies adds the ERP's `BOM Explosion Item` rows to `parts_fitting`.
