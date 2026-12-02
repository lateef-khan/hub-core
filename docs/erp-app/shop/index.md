# Shop

The shop is the framework's Webshop (the `webshop` app, which needs the `payments` app for its gateways), made ready to
sell parts. `hub_erp` names `payments` and `webshop` in `required_apps`, so `install-app hub_erp` installs them
first, and the ops kit's `apps.json` builds both into the image (`webshop` and `payments` on their `version-16`
branches). A site that had `hub_erp` before the image brought Webshop gets it from the ops kit's `migrate`
service (`install-app webshop`). `hooks.py` runs `shop.apply.apply_shop` as `after_install` and `after_migrate`
(and as a site setup step, after the purchasing defaults). It does nothing on a site without Webshop.

Customers have accounts and sign in with an email link, and a visitor can also check out as a guest (see
[Guest checkout](guest-checkout/index.md)).
Tax and shipping are the ERP's Tax Rules and Shipping Rules, and the payment gateway is a Payment Gateway
Account (PayPal Settings, Stripe Settings) that the company sets up. This app holds none of those, and no
gateway keys.

- [Website Item search index](search-index.md): Website Items stay out of the site search, so a large "Publish now"
  does not overload the queue (`shop/search_index.py`)
- [Guest checkout](guest-checkout/index.md): a visitor buys with an email and an address, with no password
  (`shop/guest/`)
- [Site defaults of the shop](site-defaults.md): the Portal, Website and System Settings a shop needs, written once
  (`shop/defaults.py`)
- [The shop look](theme.md): the Website Theme "Hub Shop" (`shop/theme.py`)
- [Paying on the framework version 16](payment.md): the Pay button and `set_as_paid` fixes (`shop/payment.py`)
- [Search](search.md): the exact part code first (`shop/search.py`)
- [Finished good filter](finished-good-filter/index.md): a tree of finished goods that narrows the product list to
  the parts that fit (`shop/finished_good_filter.py`)
- [The catalog rule](catalog-rule/index.md): which Items the shop lists (`shop/catalog_rule.py`)
- [Stock in a group warehouse](group-stock.md): Webshop's stock of a group warehouse (`shop/group_stock.py`)
- [The product list's speed](listing.md): the product list's queries (`shop/listing.py`)
