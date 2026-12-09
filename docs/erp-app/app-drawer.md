# App drawer

`app_drawer/` renames the ERP's entry in the apps screen and the app switcher to **ERP**, and gives
ERP and CRM the Hub's icons: Lucide's `boxes` and `users` as a white glyph on the Hub launcher's tile
colour (`public/images/app_drawer/`, with Lucide's ISC licence). It does not edit the ERP or CRM, and it
keeps each entry's route and permission check. An app that is not in `APP_BRANDS`
(`app_drawer/app_brands.py`) keeps its own entry.

| Where the drawer reads the list | How it is covered |
| --- | --- |
| `frappe.boot.app_data` (apps screen, app switcher) | `boot_session` hook |
| `frappe.apps.get_apps` (the whitelisted method, `/apps`) | `override_whitelisted_methods`: `get_branded_apps` |

Two reads are not covered, because the framework has no hook for them:

- `frappe.boot.apps_data.apps`, which only the first-run setup wizard's intro draws. Site setup
  finishes that wizard in code, so nobody sees it.
- The `app_data` the framework sends back after a workspace is saved, deleted or restored in the desk
  (`workspace_payload`). The drawer shows the ERP's own name and logo again until the page reloads.

With Webshop installed, the drawer also shows a **Web Shop** tile to desk users (User Type "System User"),
after the framework's own entries. It opens Webshop's `/all-products` page, and its icon is Lucide's `shopping-bag`
(`app_drawer/web_shop.py`, `public/images/app_drawer/web-shop.svg`). Website users do not see it.

A **Portal** tile (Lucide's `globe`, `public/images/app_drawer/portal.svg`) is this app's own `add_to_apps_screen` entry
in `hooks.py`. It opens the ERP's own portal, `/portal`, whose menu has the "Field Service" row (see [Service: Field
Service](service/field-service.md#service-field-service)). It is `/portal` and not `/me`: `/portal` is the portal home with the menu as its sidebar,
and `/me` is the account page. A portal menu row shows by role only, so the tile shows to the same people as the Field Service row: the roles of the
`field_service` row of the [role choices](access/index.md#role-choices) (default Projects User) and Supplier
(`service/field_service.has_app_permission`). The framework's desk app list reads only the first entry an app lists, so this stays the only one.

The drawer also shows the external apps the user may open, after the framework's own entries (see [External
apps](external-apps.md#external-apps)). This app owns the `get_apps` override, so the company app adds a tile through
`hub_erp_external_apps`, not through an override of its own.

The icons are public files of this app, so the image runs `bench build --app hub_erp`.
