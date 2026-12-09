# Desk, setup and branding

| Folder | Does |
| --- | --- |
| `navigation/` | Where the screens are: `apply_navigation` (every install and migrate) writes each Hub ERP screen as a row in the site's layer of the ERP sidebar that holds that kind of work, Stock, Quality, Setup or Integrations (see [Where the screens are](../screens.md#where-the-screens-are)); `portal_menu` keeps one row for each route in a portal page's sidebar (see [Field Service](../service/field-service.md)) |
| `site_setup/` | `run`: the setup engine. The setup wizard from `hub_erp_company`, then each step below, then the company app's `hub_erp_setup_steps` (see [Site setup](../site-setup.md#site-setup)) |
| `onboarding/` | Onboarding off (System Settings, Enable Onboarding) |
| `help_menu/` | The Help menu rows that open the framework's About dialog or a framework or ERP page hidden (Navbar Settings) |
| `public/js/hide_frappe_links.js` | the framework's links taken out of the Desk in the browser (hook `app_include_js`; see [the framework's links](../frappe-links.md#the-frameworks-own-links)) |
| `public/js/payment_schedule_dialog.js` | A stopgap: no row pencil in the ERP's "Select Payment Schedule" dialog (Create > Payment Request on a Sales Order), because that pencil opens a broken row editor (hook `app_include_js`; the why and when to remove it are in the file, under `HACK(payreq-pencil)`) |
| `branding/` | The company's name and logo in System, Website and Navbar Settings, and FCRM Settings when CRM is installed; the standard email footer off; the website footer "© <name>"; the theme of two Radix Colors scales, Website Settings' Accent and Gray, on the Desk and UI-kit website pages (see [Brand: Theme](../brand.md#theme)) |
| `access/module_access.py` | With `hub_erp_module_access`: each user's blocked modules from their roles (User `validate`, setup and every `bench migrate`) |
| `usernames/` | With `hub_erp_first_name_usernames`: a new user's username is their first name (User `before_validate`) |
| `s3/` | With the S3 app `erpnext_s3_integration` installed: the bucket, and three fixes to that app (see [S3](../s3.md#s3)) |
| `app_drawer/` | The ERP named "ERP" and CRM "CRM" in the apps screen and the app switcher, with the Hub's icons (`public/images/app_drawer/`); a "Web Shop" tile that opens `/all-products`; the external apps' tiles in `get_apps` |
| `external_apps/` | With `hub_erp_external_apps`: the apps the drawer opens in a frame inside the ERP, such as Desk, each for its roles. The DocTypes External App and External Apps Settings and the page `external-app` are in `hub_erp/` (see [External apps](../external-apps.md#external-apps)) |
| `public/js/sign_out_fan_out.js` | Signing out of the ERP signs the user out of the Hub and Desk too (hook `app_include_js`; see [External apps](../external-apps.md#external-apps)) |
| `shared/` | `ensure_document`, `set_provider_list` (the options of a provider Select, from a hook, on every install and migrate), `make_property_setter_once` (a Property Setter made once by name, never overwritten, and not made again after staff delete it; a site default `hub_erp_property_setter_made:<name>` records it), `entry_point` (for `bench execute`), the environment reader, the hook reader, `phone.py` (a phone number in its one stored form) and `http.py` (`HttpSession`, the one session for a call to an outside service; see [Outside data](../../../template/hub/conventions/outside-data.md)) |
