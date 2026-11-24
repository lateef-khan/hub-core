# Shop

The shop is Frappe's Webshop (the `webshop` app, which needs the `payments` app for its gateways), made ready to
sell parts. `hub_erp` names `payments` and `webshop` in `required_apps`, so `install-app hub_erp` installs them
first, and the ops kit's `apps.json` builds both into the image (`webshop` and `payments` on their `version-16`
branches). A site that had `hub_erp` before the image brought Webshop gets it from the ops kit's `migrate`
service (`install-app webshop`). `hooks.py` runs `shop.apply.apply_shop` as `after_install` and `after_migrate`
(and as a site setup step, after the purchasing defaults). It does nothing on a site without Webshop.

Customers have accounts and sign in with an email link, and a visitor can also check out as a guest (see
[Guest checkout](#guest-checkout-shopguest)).
Tax and shipping are ERPNext's Tax Rules and Shipping Rules, and the payment gateway is a Payment Gateway
Account (PayPal Settings, Stripe Settings) that the company sets up. This app holds none of those, and no
gateway keys.

## Website Item search index (`shop/search_index.py`)

On the first install or migrate, a Property Setter turns `index_web_pages_for_search` off for Website Item only. Frappe
queues one `update_index_for_path` job per saved Website Item, so "Publish now" on a large catalog (about 9,000 items)
went over Frappe's 500-job queue limit and failed with QueueOverloaded. Other web pages keep the site search. The site
default `hub_erp_shop_search_index_off` records that it ran: a company that wants shop items in the site search turns the
box back on in Customize Form, and it stays.

## Guest checkout (`shop/guest/`)

A visitor adds to the cart and pays with an email, a name, a phone and an address, with no password. Webshop has no
guest checkout of its own (it sends a guest to the login page), and no free one exists for Frappe, so this is it.

How it works, in the order the guest meets it:

1. **A guest adds to the cart.** `public/js/guest_checkout.js` calls `shopper.start`, the one guest-callable method
   that makes records. It makes a **shopper**: a Website User with a random address at `guest.invalid`, the Customer
   role, and the Customer and Contact that Webshop's own `get_party` makes, in the guest Customer Group. The browser
   is signed in as it, the page reloads and the item is added. From here the cart, the order page, the Pay button
   and the payment run as for any signed-in customer, so the two v16 payment fixes (`shop/payment.py`) and whichever
   Payment Gateway Account Webshop Settings names apply unchanged. No gateway is named in this app.
2. **Your details** (`details.py`). The cart page shows a card for the email, name, phone, optional company and the
   shipping (and billing) address, whose State / Province is a drop-down of the country's states that holds the code
   (see [State / Province](state-province.md)). It writes them on the shopper's own Customer (`hub_erp_guest_email`), its
   Contact, and two Addresses, and sets them on the cart. **Nothing the guest types links the order to an existing
   Customer, Contact or User**, so a stranger who types a dealer's email gets the guest price list and cannot see or
   change anything of the dealer's. An order from such an email stays on its own guest Customer. The email's one
   lookup, at Place Order, only decides whether a User is made for it (step 3).
3. **Place Order** (`checkout.py`, an override of Webshop's `place_order`). Signed-in customers get Webshop's method
   unchanged. A shopper's order also gets the guest's email as its contact email (so the Payment Request and the
   gateway see a real payer), a User for that email (no password, no welcome mail, so the email link works later), and
   an email with the order and its link. No User is made when the email belongs to a Contact that is linked to a
   Customer that is not a guest Customer (one in the guest group, not disabled, with no price list and a guest email):
   Frappe would write the guest's name over the Contact's, even when the Contact has a User under another email. The
   page then goes straight to the Pay step in the same session: paying never depends on opening an email.
4. **Later** (`order_link.py`). The order page and the email carry `/guest-order?order=...&exp=...&_signature=...`,
   signed with Frappe's `get_signed_params` (HMAC-SHA512 with the site secret). It works for a **guest order**: a Sales
   Order whose Customer has `hub_erp_guest_email` set, whoever may sign in to that Customer. It expires after the
   number of days in Webshop Settings (60). The link signs no one in. A guest sees that one order, read-only (status, items,
   totals), and a Pay button while the order is unpaid and Webshop Settings has checkout on. The Pay button posts
   to `shop/payment.py` `pay_guest_order`, which checks the signature again and makes the Payment Request for that
   order only; after the payment the gateway comes back to the link. Someone signed in who may read the order goes
   to its order page. Someone signed in who may not stays signed in and is asked to sign out first, so a link from a
   stranger cannot swap their session. A bad, altered or expired link, or a signature for another order, says
   "invalid or has expired". The link is a bearer secret: anyone who holds it sees and can pay that one order, and
   nothing else of that guest or of any other customer.
5. **Sign in later** (`claim.py`). When someone signs in with the email link (the proof of the mailbox), the guest
   Customers that carry their email get them as a Portal User, so Webshop shows the guest orders in their account.
   The Customers are not merged.
6. **Clean-up** (`cleanup.py`, `daily`). A shopper older than 7 days with no order, no submitted Quotation, no Payment
   Request and a cart that has not changed is deleted with its cart, Addresses, Contact and Customer. The job reads
   past the shoppers it keeps, so shoppers that ordered never stop it; it deletes at most 200 a run.

**Before the cart: no Customer "Guest"** (`visitor_party.py`). A visitor who is not signed in is Frappe's user "Guest".
Webshop's `get_party` asks for its party to price a part and to show the cart, and on the first visit made a shared
Customer "Guest" with a Contact "Guest-Guest". `visitor_party.install` (a `before_request` and `before_job` hook) wraps
`get_party` so "Guest" gets a Customer that is never saved and has no name; the prices and the empty cart a visitor sees
do not change, and a shopper and every signed-in user get Webshop's own party. A site that made the Customer "Guest"
before keeps it. To remove it, delete the Contact "Guest-Guest" and then the Customer "Guest" in Desk (or with
`bench --site <site> console`: `frappe.delete_doc("Contact", "Guest-Guest")`, `frappe.delete_doc("Customer", "Guest")`,
`frappe.db.commit()`). ERPNext refuses to delete a Customer that a saved document names; disable that one instead.

Settings, on Webshop Settings (a "Guest checkout" section made on install and migrate; the box is on until someone
unticks it): **Allow Guest Checkout**, **Guest Customer Group** (empty keeps Webshop's Default Customer Group) and
**Guest Order Link Valid (Days)**. With the box off, or with Webshop off, a guest gets Webshop's login page.

Abuse limits, all Frappe's own: `shopper.start` 30 an hour per IP address, a guest's order 20 an hour per IP address
and 3 an hour per email, and Frappe's cap on new Users (`throttle_user_limit` in the site config, 60 an hour by
default). Past that cap a guest is sent to the login page; raise the number in the site config if the shop gets more
new guests an hour. The IP limits trust the address Frappe reads from the proxy's `X-Forwarded-For`, so the proxy must
set it to the real client address; the cap on new Users does not depend on it. There is no captcha. The guest's email
gets one mail per order, at most 3 an hour.

Known edges: an unpaid guest order is a Sales Order like any other unpaid Webshop order, and nothing here cancels it.
The new Customer of each guest session is not merged with the guest's earlier ones; merge them in Desk if you want one.

## Site defaults of the shop (`shop/defaults.py`)

Written once. A site default records that a group was applied (`hub_erp_shop_settings_applied`,
`hub_erp_shop_portal_menu_slimmed`), so a person who changes a value afterwards keeps the change.

| Group | Writes |
| --- | --- |
| Settings | Portal Settings `default_role` = `Customer` (only while empty); Website Settings `disable_signup` off, so a customer can make an account (Frappe ships it on); System Settings `login_with_email_link` on |
| Portal menu | Portal Settings' menu rows for Projects, Quotations, Issues, Timesheets and Material Request are ticked off. Orders, Invoices, Shipments, Addresses and the supplier rows stay. Frappe fills the menu in its migrate step, so a menu with no rows yet is slimmed by the next run |

## The shop look (`shop/theme.py`)

The Website Theme **Hub Shop**: a white page, a frosted white header, black pill buttons, soft grey cards, a
quiet footer and pure black as the one accent. It is a theme, so it is data a company can change; it is not
a custom page. Nothing in it names a company, a logo or a colour of one.

- The SCSS is in `shop/theme/overrides.scss` (Bootstrap variables, compiled before Bootstrap) and
  `shop/theme/custom.scss` (the rules). Each install and migrate writes the two files into the theme record, and
  saves the theme (Frappe compiles it on save) only when a file differs. Edit the files, not the record.
- The colours are four Color records (`Shop Black`, `Shop Ink`, `Shop Grey`, `Shop White`), made once. A
  company that wants another accent points the theme's Primary Color at its own Color record, or changes the
  record's value. This step never writes either back. The buttons, the checkboxes and the login page use
  `$primary`, so they follow. Frappe 16's login components reset `$primary` to its own near-black
  (`frappe/public/scss/espresso/_colors.scss:26`) after the theme's Primary Color is read, so `overrides.scss`
  keeps the Color's value in `$hub-primary` and `custom.scss` puts it back.
- Website Settings, "Website Theme" is set to Hub Shop only while it is empty or Frappe's "Standard". A theme a
  person chose stays.
- No Google Font: the theme's Google Font field is empty, because it makes each visitor's browser call
  `fonts.googleapis.com`. The font stack is the system's, then the Inter that Frappe bundles.
- Webshop's own stylesheet loads after the theme and reads Frappe's CSS variables (`--gray-100`,
  `--card-border-radius`, `--text-muted`, ...); `custom.scss` sets those, so Webshop's markup is not changed.
  Frappe 16's login components (`es-button`, `es-input`) load after the theme, so their rules use `!important`.
  Add to Cart draws a black icon on a black button unless `--icon-stroke` is white, which `custom.scss` sets.
- The cart page fits a phone through `custom.scss` only. Webshop hides two of the Items table's four columns below
  992px, but its Net Total row still has five cells, so the table grew wider than the card and cut off the amounts.
  Below 992px the Net Total footer is a bottom caption that spans the full table width, with a flex row inside, so
  its amount lines up with the item amounts; below 576px each item stacks (item, then quantity and amount). Webshop's
  own rules start with `#page-cart` and the cell widths are inline styles, so these rules start with `#page-cart` and
  use `!important` on the width. There is no unit test for the CSS (it has no source of truth outside itself);
  the check is the phone screen in the release test.
- `public/js/shop_grid_view.js` (`web_include_js`) opens the product list as a grid: Webshop reads the view
  from the browser's `localStorage` and shows a list when nothing is stored
  (`webshop/www/all-products/index.js:8`). A visitor who picked a view keeps it.

## Paying on Frappe 16 (`shop/payment.py`)

Three of Webshop's steps fail for a customer on Frappe 16. All three are carried here as overrides. They are not
sent upstream: the captain decided the shop's payment code stays in Hub Core.

1. **The Pay button gives 403.** Webshop's order page links to ERPNext's `make_payment_request`
   (`webshop/templates/pages/order.html:41`). Since ERPNext commit `a5c83dd11e` (2026-02-16, "fix: better
   permissions on make payment request") the method needs the Create right on Payment Request and the Read
   right on the order (`erpnext/accounts/doctype/payment_request/payment_request.py:589-590`). A customer has
   neither: the Customer role has no Payment Request right, and customers see orders through the portal rule
   (`has_website_permission`), not through Desk rights. Desk read rights on Sales Order are not safe to give,
   since a customer could then read orders through the REST API.
   `hub_erp.shop.payment.make_payment_request` stands in for ERPNext's method
   (`override_whitelisted_methods`). A user who passes ERPNext's two checks gets ERPNext's method with all
   their arguments. Anyone else gets a Payment Request only for a Sales Order or Sales Invoice that the portal
   rule lets them read, made with raised rights, with these arguments and no others: `dt`, `dn`,
   `submit_doc=1`, `order_type="Shopping Cart"`, and `recipient_id` from the order's contact email (not from the
   caller; without it the gateway gets "Administrator" as the payer). A Purchase Order, which a supplier can read
   through the same rule, is refused.
2. **A paid order stays unpaid.** The gateway page calls the Payment Request's `on_payment_authorized` in the
   customer's session (`payments/templates/pages/stripe_checkout.py:71-85`, `make_payment`). Webshop's override
   calls `set_as_paid()` (`webshop/webshop/doctype/override_doctype/payment_request.py:39`), which makes a
   Payment Entry, and that needs account rights a customer lacks. The gateway wraps the call in `except
   Exception: frappe.log_error(...)` (`payments/payment_gateways/doctype/stripe_settings/stripe_settings.py:251-256`),
   so the card is charged, the customer sees "payment success", and the request stays "Requested" with no
   Payment Entry (frappe/payments issue 204). `hub_erp.shop.payment.PaymentRequest` extends Webshop's class
   (`override_doctype_class`) and runs `set_as_paid` with raised rights.
3. **A payment made while not signed in stays unpaid.** Webshop's `on_payment_authorized` returns at once for a Guest
   session (`webshop/webshop/doctype/override_doctype/payment_request.py:18-19`), and ERPNext 16's own Payment Request
   has no `on_payment_authorized`. So a customer who opens a Payment Request's email and pays without signing in is
   charged, sees the gateway's "Payment Success" page, and the request stays "Requested". `PaymentRequest` marks such
   a payment paid itself, with raised rights, for any Payment Request against a Sales Order: a guest's shop order
   (then it goes back to the order's signed link) and an order staff asked payment for with Create > Payment Request
   (then the gateway's success page stays, and its Continue goes to the home page). Only a gateway's callback calls
   `on_payment_authorized` (PayPal's `confirm_payment`, Stripe's and Braintree's `finalize_request`, Razorpay's), after
   the gateway confirmed the payment, with the status "Completed" (or "Authorized"); it is not a whitelisted method,
   so a request cannot call it. A Phone request (M-Pesa) is left to Webshop: its callback is not signed.

All three raise rights the way Webshop's `place_order` does: `system_permissions()`
(`webshop/webshop/shopping_cart/cart.py:25-48`, used at `:125`).

Frappe lets the app that comes last in the installed apps win a hook that two apps set, so Webshop's own
`Payment Request` class would win over this one on a site that got `hub_erp` first and Webshop later. Each
install and migrate puts `payments` and `webshop` just before `hub_erp` in that list when they are after it
(`shop/app_order.py`; Desk's "Update Hooks Resolution Order" button writes the same list). The other apps
keep their order.

A PayPal payment also fails with `'str' object has no attribute 'get'`, because PayPal's reply comes back as a
string. `shop/paypal_nvp.py` reads it as a dict again until frappe/payments ships its fix (issue #256, PR #259);
its docstring says why and how. Search for `TODO(paypal-nvp)` to find every piece to remove then.

## Search (`shop/search.py`)

Webshop finds a part by `like %term%` on its code, name and long description, which reads the whole table
(`webshop/webshop/product_data_engine/query.py:200-221`). Two calls stand in for Webshop's
(`override_whitelisted_methods`): the listing page's `get_product_filter_data` and the search box's `search`. Each finds
the parts through the Item rule's index (ERPNext's Item Search Index, see [Search](search.md#items)), the code or the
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

## Finished good filter (`shop/finished_good_filter.py`)

The box on the left of the product list: a tree of finished goods. The levels are the company's choice (for example
Brand > Type > Model, or Item Group alone). A visitor opens a group, then the next, and ticks the finished goods they own. The list shows the parts that fit the ticked finished goods, the search box above the list
searches inside them, and with nothing ticked the list is every part. The list is always paged (Webshop's 24 a page),
and the box opens one level at a time (a page of 50 finished goods at the last level), so nothing loads whole.
The tick is kept in the address (`?field_filters={"finished_good": ["FG-001"]}`), so refresh, back and a shared link keep it.

The address key is `finished_good`.

Every word a shopper sees in the box, on a part's page and on the drawing page goes through `_()` or `__()`, so a company sets its own words (for example "machine" for "finished good") in ERPNext's Translation list, and the box title in the settings.
On a public page Frappe leaves the dictionary `__()` reads empty, so the first script of `web_include_js` is a page, `/shop_script_messages.js` (`www/shop_script_messages.js`, and `shop/script_messages.py`), that fills it for the visitor's language with the translated strings of the scripts after it. A new `__()` in one of those scripts needs nothing more.

**The page: Shop Finished Good Filter Settings** (System Manager; Setup > Settings > Shop Finished Good Filter). Tick **Enabled**, then fill:

| Field | What it is |
| --- | --- |
| Title | The title of the box |
| Levels | A table of Item fields, top to bottom, for example Brand, then Item Group. The finished good is the last level |
| Finished good filters | These say which Items are finished goods. They are in Frappe's own filter format, the one a list view and a Number Card save: a JSON list of `[doctype, fieldname, operator, value]`. **Set filters** opens Frappe's filter picker on Item. Every filter must pass. Any operator of the picker works. **descendants of (inclusive)** on a field that links to a tree, such as Item Group, takes the group and every group under it, at any depth. Shop Catalog Settings keeps its filters the same way |

Saving refuses a level that Item does not have or names twice, and filters that are not a list of filters, that read a field Item does not have, or that Item cannot run. With no filter, saving warns that every Item with a default BOM is a finished good. Enabled with no level is refused. No deploy is needed to change a brand.

A company app that wants a filter writes this page. It sets `enabled`, `title`, `levels` and `filters` (a JSON text of the list) and saves the page, so the checks above run.

Not enabled: the shop has no finished good filter. The page is Webshop's own and nothing is drawn. The
script still loads, but it changes nothing: the search box keeps Webshop's drop-down of ten parts, the paging is
Webshop's Prev and Next with no count, and the listing call answers what Webshop answers (with the exact-code-first
order of `shop/search.py`).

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
  finished good; a finished good whose BOM holds the part on two lines counts once). The field names come from the Levels and filters of the settings page, and Frappe checks the filters; every value is a bound parameter.
- **Indexes.** Finished good to parts uses BOM `item`, then BOM Item `parent`. Part to finished goods uses BOM Item `item_code`,
  then the BOM. The one new index is BOM Item (`parent`, `item_code`), which holds the part code so the read stays inside the index (`shop/indexes.py`, with the Website Item index of the list). Measured on a large catalog (about 30,000 Items, 700 finished goods, 100,000 BOM lines): 0.7 ms for
  the parts of one finished good, 13 ms for 50.
- **Multi-level BOMs** are not followed: a part counts only when it is a line of the finished good's own BOM. A company with
  sub-assemblies adds ERPNext's `BOM Explosion Item` rows to `parts_fitting`.
- **The script** (`public/js/shop_finished_good_filter.js`, `public/css/shop_finished_good_filter.css`, in `web_include_js` and
  `web_include_css`) asks `get_finished_good_nodes` first, and Webshop's list waits for the answer before it draws. Only
  when the answer is `enabled: true` does it draw the box, make the search box filter the list in place, write
  "1-24 of N parts" and add a button that opens the filter on a phone (Webshop hides the filters under 768 px and
  draws no button). On a part's page it adds "Fits N finished goods" (`get_finished_goods_for_part` answers none when the filter
  is off). With finished goods picked, it also puts the drawing cards above the list, and on a part's page the "See it on the
  drawing" links (`public/js/shop_drawing_cards.js`; see [Parts diagrams in the shop](exploded-view.md#parts-diagrams-in-the-shop-exploded_viewshoppy)).
  In the box, a machine row shows the name (it wraps, never cut with "…") and the model number on its own small line under it; the chosen machines sit in a
  one-line slot of fixed height under the search box (always there, "No machine picked" when empty) that scrolls sideways, so a pick never moves the list;
  and on a screen 768 px or wider the filter column stays on screen and scrolls by itself (`#product-filters` is `position: sticky`), while the page keeps its one scrollbar.
  The product list is one scrolling list (`public/js/shop_grid.bundle.js`, `public/js/shop_grid/ShopGrid.vue`, `public/css/shop_grid.css`; the shared list in its
  `window` mode, see [the shared list](frappe-ui-pages.md#the-shared-list-a-list-that-loads-more-as-the-user-scrolls)): it draws only the cards near the screen, each with
  Webshop's own card markup (`ProductGrid.get_image_html` and `get_card_body_html`; the list view uses `ProductList`'s), 3 cards a row (2 on a phone, 1 in the list
  view), asks for the next 24 parts a few rows before the end with Webshop's own listing call, and shows "N parts" in a bar that stays on top. The page address follows
  the page under the top of the list (`?start=48`, written with `history.replaceState`, so Back still leaves the list); a refresh or a link opens there. A real
  `<nav>` of `<a href="?start=N">` links to the page before and after replaces Webshop's Prev and Next buttons, so a crawler that runs JavaScript reaches every part.
  Back from a part's page puts the list where it was: Frappe answers the page with `no-store`, which turns off the browser's back-forward cache, so the loaded parts and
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

**Checking it on a site.** `shop/__tests__/test_live_finished_good_filter.py` makes finished goods, a disabled finished good, an older
BOM and published parts, and checks the tree, the parts of a finished good, the "fits" list and Webshop's listing call with
a pick: `bench --site erp run-tests --module hub_erp.shop.__tests__.test_live_finished_good_filter`.

## The catalog rule (`shop/catalog_rule.py`)

Webshop lists an Item when it has a published Website Item, and nothing makes one except a person. The catalog rule
makes and publishes them from rows, so a company says which Items its shop sells. It is a Single,
**Shop Catalog Settings** (System Manager; Setup > Settings > Shop Catalog):

| Field | Does |
| --- | --- |
| Publish rows | The rows of the rule (below). An Item is listed when **any** row takes it. No rows: the rule is off, and nothing here runs |
| Only items with a price | For every row: an Item is listed only when it has an Item Price greater than zero in the Price List of Webshop Settings, with no Customer set, and valid today (Valid From empty or today or before, Valid Up To empty or today or after). Saving the settings is refused while Webshop Settings has no Price List |
| Website Warehouse | The warehouse whose stock the shop shows (a Link to Warehouse; a group warehouse is fine: the stock of the warehouses under it is added up, in one query for each part, see [Stock in a group warehouse](#stock-in-a-group-warehouse-shopgroup_stockpy)). The rule puts it on the Website Items it makes, and on a marked Website Item that has none. Empty: the rule sets no warehouse, as before |

Each row (the child table **Shop Catalog Row**) takes the Items that pass all of its tests. A test that is empty passes:

| Row field | Test |
| --- | --- |
| Row | A name for the people who read the list. The rule does not use it |
| Item groups | One Item Group on each line. The Item is in one of them or in a subgroup. Empty: any group, so the row then needs a filter |
| Only items matching (Set item filters) | The Item itself matches these filters |
| Only items in the BOM of items matching (Set BOM filters) | The Item is a line of the default, active, submitted BOM of an Item that matches these filters |

The two filters are Frappe's own filters, the ones a list view and a Number Card use. **Set item filters** and
**Set BOM filters** open that picker on Item (`frappe.ui.FilterGroup`), and the picks are saved in the row as a JSON
list of `[doctype, fieldname, operator, value]`. They are not about brands or machines: a filter may use any Item
field, a custom field too, and a table of Item (such as Item Default). Frappe makes every value a bound parameter. The
settings refuse a save when a filter reads a field Item does not have, or when Item cannot run it (an unknown
operator, say), and when a row has no Item Group and no filter (it would list every Item), names a group twice, or
names a group that does not exist. A BOM filter takes the BOM lines the same way the finished good filter does (see
"Finished good filter"): only a default, active, submitted BOM counts, and a BOM of another version, or one that is not
submitted, takes nothing.

Example for a company that sells the parts and the machines of two brands: a row **Parts** with Item groups `Spare
Parts` and the BOM filter *Brand in Acme, Birch*; and a row **Machines** with the Item groups of the machine types
(`Type A`, `Type B`, one on each line) and the item filter *Brand in Acme, Birch* and *Disabled = No*. A
different company could say "the Items whose Species is a mammal that swims in the ocean" in the same way, with a
custom field.

An Item is **in the rule** when it is enabled, any row takes it, and, with the price box ticked, it has that price.
Webshop's Website Item is the same record a person makes by hand, so the rule marks the
ones it makes with a Custom Field on Website Item, **Published by the catalog rule** (`published_by_catalog_rule`).
It changes only marked Website Items:

| The Item | Its Website Item | The rule |
| --- | --- | --- |
| in the rule | none | makes it with the mark, published (Webshop's `make_website_item`) |
| in the rule | marked, unpublished | publishes it |
| not in the rule | marked, published | unpublishes it |
| any | not marked: a person made it | nothing. It stays as the person left it, listed or hidden |

It **never deletes** a Website Item. A Website Item that a person made is never published or unpublished by the
rule, whether its Item is in the rule or not. A person takes a marked Website Item over by unticking its mark.
Turning the rule off (deleting every row) does nothing to the Website Items it made: they stay listed until a person
unpublishes them, or a row is added again.

**Why the Website Warehouse.** With *Show Stock Availability* on and *Allow items not in stock* off (Webshop
Settings), Webshop reads the stock of the Website Item's own `website_warehouse`. A Website Item with none reads "Out of
stock", and its page has no **Add to Cart**, whatever is on hand. Set the Website Warehouse once here, instead of on
every Website Item. The rule fills it only when the Website Item is marked and has none: a warehouse that is already
there stays, and a Website Item that a person made is never touched. It fills it on save and on **Publish now**, so
after you set the field, press **Publish now** to fill the Website Items the rule made before. Its message counts
them as "warehouse set".

Webshop already unpublishes the Website Item of an Item that is disabled, and publishes it again when the Item is
enabled (`webshop/webshop/crud_events/item/update_website_item.py`), whatever the rule says. The rule's own hook runs
after Webshop's, so a marked Website Item whose Item is enabled again out of the rule is unpublished again.

When it runs:

- **Item saved** (hook `on_update` on Item): the one Item is brought to the rule. A person who moves an Item out of a
  listed group unpublishes its Website Item (the record stays); a new Item in a listed group is listed. A part with a
  BOM filter is tested against the BOMs it is on, so it reads little. The BOMs and the parent Items are read when the
  part is saved or on "Publish now": a change to a BOM, or to an Item that a BOM filter matches (a machine that
  changes brand), reaches its parts at the next of those two.
- **Item Price saved or deleted** (hooks `on_update` and `after_delete` on Item Price): only for a price in the
  Price List of Webshop Settings, and only while the rule is on. With the price box ticked, a first price lists the
  Item, and a price set to zero or deleted unpublishes it. A price that starts or ends on a date has no save on that
  day, so the Item changes on the next save or "Publish now".
- **Publish now** (the button on the settings, a background job on the long queue): every Item, with a count of
  Website Items published (made or published again), unpublished, and given the Website Warehouse (a marked Website
  Item that had none and needed nothing else). It commits every 100 Items, so a stopped run
  keeps its progress and the next run finishes it; a second run changes nothing. An Item that fails is rolled back,
  goes to the Error Log and is counted, and the run goes on to the next Item. The settings must be saved first: the
  job reads the saved rule. The counts go in a message to the person who pressed the button. With a failed Item, the
  message is an orange warning that says how many failed. A run of 200 Items took 3 seconds on a test site, so a shop
  of 10,000 parts takes a few minutes.

A failure in the save hooks goes to the Error Log and never stops a person saving an Item or a price. Nothing runs
during an install, a migrate or a patch. The rule does not change what Webshop does with the Item Group's own "Show in
Website" box. It does not change the shop's own filters either, which are Webshop's, and the finished good filter (see
"Finished good filter") is its own change.

A row whose Item Groups are all gone from the site takes no Item, and does not turn the rule off.

**Checking it on a site.** `shop/__tests__/test_live_catalog_rule.py` makes groups, Items, brands, machines with a BOM
and prices, and checks the rows, both filters, the price check, the settings' refusals and the job's message:
`bench --site erp run-tests --module hub_erp.shop.__tests__.test_live_catalog_rule`.

## Stock in a group warehouse (`shop/group_stock.py`)

For a group warehouse, Webshop reads the stock of each warehouse under the group with its own query
(`webshop/webshop/utils/product.py` `get_web_item_qty_in_stock`), and the product list does that twice for each part:
once for the price and stock, once for the "in stock" mark (`webshop/templates/pages/wishlist.py`
`get_stock_availability`). With a group of about 2,000 bin locations that was about 4,080 queries for each part, and the
first page of 24 parts ran past the 120-second time-out, so the list stayed empty. `hooks.py` runs
`shop.group_stock.install` in `before_request` and `before_job`. It wraps both Webshop functions so that a group
warehouse is read in one query for each, over every warehouse inside the group in the warehouse tree (the group
included, as ERPNext's `get_child_warehouses`). The sales UOM's conversion factor and the expired batches are taken
into account as Webshop does. A warehouse that is not a group goes to Webshop's own function, unchanged.
The product list reads the "in stock" mark of a whole page at once now (next section), and reads Webshop's stock
function only for a product bundle's parts.

## The product list's speed (`shop/listing.py`)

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
- The party and the price list are read once for the page, in Webshop's order, and each part gets ERPNext's
  `get_price` with them, as `get_product_info_for_website` gives it. The list uses only the price of that answer, so
  its stock and UOMs are no longer read. The price stays ERPNext's, part by part: a Pricing Rule may be for one part,
  its group or its brand.
- The "in stock" mark is one query for the page for each Website Warehouse, over the Bins of the warehouse and, for a
  group, of every warehouse under it (as [Stock in a group warehouse](#stock-in-a-group-warehouse-shopgroup_stockpy)).
  A part on back order is not in stock; a part that is not a stock item is in stock, or with a warehouse gets
  Webshop's own answer (a product bundle's parts). The wishlist is one query.
- A search term filters by the parts the Item rule finds (`shop/found_parts.py`), in place of Webshop's `like %term%` on four
  fields: one more row in `filters`, so the page, the count and the other filters, a picked finished good too, stay Webshop's.

The parts, their order, their prices, the marks and the count are Webshop's. A page of 24 parts runs about 100
queries instead of about 320, and the count sends one row instead of about 9,000. `shop/__tests__/test_live_listing.py`
runs Webshop's listing call with both queries on a test site and checks the answers are the same.
