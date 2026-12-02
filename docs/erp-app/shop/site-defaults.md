# Site defaults of the shop (`shop/defaults.py`)

Written once. A site default records that a group was applied (`hub_erp_shop_settings_applied`,
`hub_erp_shop_portal_menu_slimmed`), so a person who changes a value afterwards keeps the change.

| Group | Writes |
| --- | --- |
| Settings | Portal Settings `default_role` = `Customer` (only while empty); Website Settings `disable_signup` off, so a customer can make an account (the framework ships it on); System Settings `login_with_email_link` on |
| Portal menu | Portal Settings' menu rows for Projects, Quotations, Issues, Timesheets and Material Request are ticked off. Orders, Invoices, Shipments, Addresses and the supplier rows stay. The framework fills the menu in its migrate step, so a menu with no rows yet is slimmed by the next run |
