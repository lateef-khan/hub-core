# The finished good filter's script

- **The script** (`public/js/shop_finished_good_filter.js`, `public/css/shop_finished_good_filter.css`, in `web_include_js` and
  `web_include_css`) asks `get_finished_good_nodes` first, and Webshop's list waits for the answer before it draws. Only
  when the answer is `enabled: true` does it draw the box, make the search box filter the list in place, write
  "1-24 of N parts" and add a button that opens the filter on a phone (Webshop hides the filters under 768 px and
  draws no button). On a part's page it adds "Fits N finished goods" (`get_finished_goods_for_part` answers none when the filter
  is off). With finished goods picked, it also puts the drawing cards above the list, and on a part's page the "See it on the
  drawing" links (`public/js/shop_drawing_cards.js`; see [Parts diagrams in the shop](../../exploded-view.md#parts-diagrams-in-the-shop-exploded_viewshoppy)).
  In the box, a machine row shows the name (it wraps, never cut with "…") and the model number on its own small line under it; the chosen machines sit in a
  one-line slot of fixed height under the search box (always there, "No machine picked" when empty) that scrolls sideways, so a pick never moves the list;
  and on a screen 768 px or wider the filter column stays on screen and scrolls by itself (`#product-filters` is `position: sticky`), while the page keeps its one scrollbar.
  The product list is one scrolling list (`public/js/shop_grid.bundle.js`, `public/js/shop_grid/ShopGrid.vue`, `public/css/shop_grid.css`; the shared list in its
  `window` mode, see [the shared list](../../frappe-ui-pages/shared-list.md#the-shared-list-a-list-that-loads-more-as-the-user-scrolls)): it draws only the cards near the screen, each with
  Webshop's own card markup (`ProductGrid.get_image_html` and `get_card_body_html`; the list view uses `ProductList`'s), 3 cards a row (2 on a phone, 1 in the list
  view), asks for the next 24 parts a few rows before the end with Webshop's own listing call, and shows "N parts" in a bar that stays on top. The page address follows
  the page under the top of the list (`?start=48`, written with `history.replaceState`, so Back still leaves the list); a refresh or a link opens there. A real
  `<nav>` of `<a href="?start=N">` links to the page before and after replaces Webshop's Prev and Next buttons, so a crawler that runs JavaScript reaches every part.
  Back from a part's page puts the list where it was: the framework answers the page with `no-store`, which turns off the browser's back-forward cache, so the loaded parts and
  the part at the top of the screen are kept in `sessionStorage` under the address and put back on a back or a reload. A call for the next page that fails ends the list in
  "Could not load more parts" with a "Try again" button. A search or a pick that fits no part says "No parts fit {machine}" with "Remove this machine" and "Search all
  parts". Without the bundle (not built) the page falls back to Webshop's own list and paging. The bundle is on every web page, like the other `web_include_js` files;
  it is about 38 KB gzipped (Vue and TanStack Virtual are in it) and 1 KB of CSS.
  It adds to Webshop's `ProductView` and changes none of Webshop's files, and
  it uses the theme's CSS variables, so it changes no theme file.
- **Webshop updates.** The script changes `ProductView` methods (`make`, `get_query_filters`,
  `change_route_with_filters`, `add_paging_section`, `render_grid_view`, `render_list_view`, `bind_view_toggler_actions`,
  `render_no_products_section`), calls the card methods of `ProductGrid` and `ProductList` one part at a time, replaces `webshop.ProductSearch` and wraps `frappe.call` for the
  listing, cart and wish list methods. Webshop's `version-16` branch has no tags, so an update can break it without a notice. CI loads
  Webshop's newest `version-16` script with this one in headless Chrome, ticks a finished good and counts the cards, scrolls the list, leaves it for a part and
  comes back (`browser-check/shop_finished_good_filter.check.mjs`, which builds the bundle with the Vite of `frontend/`: run `npm ci` there first). To run it: clone `frappe/webshop` (branch `version-16`), then
  `WEBSHOP_DIR=<clone> npm run check:shop` in this folder.
- **Not in it.** The tree stays closed after a reload (the chips still show the pick). There is no "tick the whole
  level". Every level sorts A to Z. The page cost of price and stock is Webshop's own (about 50 ms a part).
