# Purchasing settings

The first part of the supplier and purchase order work: fields and settings. The usage job reads some of
them (see [Usage](usage.md#usage)), the ordering job reads the order cycle (see [Ordering](ordering.md#ordering)), and the Supplier PI check reads
the price tolerance (see [Supplier PI](supplier-pi.md#supplier-pi)). The fields that "Send to supplier" reads are in [Purchasing](purchasing.md). No
ERP field is hidden or changed. `hooks.py` runs `purchasing.apply.apply_purchasing` as `after_install` and `after_migrate`,
on a site with the ERP, and site setup runs it again after the setup wizard (see [Site setup](site-setup.md#site-setup)). A second
run changes nothing a user set.

- **Order cycle on Supplier Group.** `order_every_weeks` (empty or 0: no cycle), `order_weekday`,
  `order_start_date`, and the read-only `last_order_date` and `next_order_date`. A user makes the groups
  and sets each group's cycle; nothing here names a supplier or a group. On save, `next_order_date` is
  the first order day after `last_order_date` (the first one on or after `order_start_date` when there is
  none): the `order_weekday` that is a whole number of `order_every_weeks` weeks from the first
  `order_weekday` on or after `order_start_date`. It is empty while the cycle is not complete. The weekday
  and start date are required when `order_every_weeks` is above 0. The rule is the plain function
  `purchasing.order_cycle.next_order_date`, which the ordering job uses again after it sets `last_order_date`.
- **"Purchasing" section of Buying Settings**, on its first tab, Defaults, after `supplier_group`:

| Field | Default | Is |
| --- | --- | --- |
| `stock_warehouse` | empty | The warehouse, with the ones under it, that stock is counted in. The usage job and the ordering job need it (see [Usage](usage.md#usage), [Ordering](ordering.md#ordering)) |
| `usage_days` (label "Usage Window (Days)") | 180 | The rolling window: the last this-many days, today included, of outflow behind an item's daily usage. Above 0 |
| `reorder_mode` (label "Reorder Mode") | Typed by hand | Who sets the Item Reorder level and quantity: "Typed by hand" (the user types them; the usage job writes no row) or "From usage" (the usage job writes them). See [Usage](usage.md#usage) |
| `cover_days` (label "Order Cover (Days)") | 30 | Days of usage an order covers. Above 0. Used in the "From usage" reorder mode |
| `safety_days` (label "Safety Days") | 0 | Days of usage kept as a buffer, added to the lead time days in the reorder level. Not below 0. Used in the "From usage" reorder mode |
| `usage_stock_entry_types` | one row, "Material Issue" | The Stock Entry Types that count as usage (child DocType `Usage Stock Entry Type`) |
| `add_lead_time_demand` | on | Add the usage during an item's Lead Time Days to its reorder level, as the ERP's report does. Used in the "From usage" reorder mode |
| `pi_price_tolerance` | 5 (percent) | How far a supplier invoice price may be from the list. Not below 0 |

A default goes in only where nobody decided yet: a number or check with no stored value (a saved 0 stays),
a table with no row. A Stock Entry Type the site lacks waits for the next run (`bench migrate` or site setup).

**Example: six months of usage.** A company that wants six months of usage can set 183 days for the window, the cover and
the Safety Days, with Add Lead Time Demand off. The level is then the quantity (plus the Item's Safety Stock). The
Item's Safety Stock is added to the level only, so an item with a Safety Stock above 0 has a level above its
quantity. An item with no usage and a Safety Stock above 0 gets level = qty = Safety Stock, so the ordering job can
order it.

- **"Draft Purchase Orders Ready" Notification.** The reminder is the framework's own Notification, not a setting.
  The first run makes it once: on Supplier Group, event Value Change of `last_order_date` (the ordering job
  sets that date when it has made a group's draft Purchase Orders), the bell ticked ("Send System
  Notification"), the Email channel, and one recipient row for each role of the `draft_po_recipients` row of the [role choices](access/index.md#role-choices) that the
  site has (default "Purchase User"). The text links to the
  group's draft Purchase Orders. It is a normal Notification, not a standard one, so users change it in the
  Notification list at any time: the recipients, the CC, the text, the bell or the email, or switch it off.
  The site default `hub_erp_draft_po_notification_made` records the first run, so a Notification a user
  edited, renamed or deleted is never made or changed again. A site that has a Notification of that name
  already keeps it as it is. A site with none of those roles waits for the next run. A later change of the row does not
  reach a Notification made already.
  It needs the site's outgoing Email Account, which the front door email setup (`front_door/email.py`)
  already makes; with none, the framework's email step fails first and skips both the email and the bell.
  The link filters on Purchase Order's own `supplier_group` field, which the ordering job sets on the
  drafts it makes (see [Ordering](ordering.md#ordering)).
