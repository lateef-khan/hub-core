# Service: installed base

A customer's installed base is the units they own, and a unit's service history is everything that happened to it. Both are
built on the **Serial No** and read what ERPNext and this app already keep; no new DocType.

**Where and when a unit was installed.** ERPNext's **Installation Note** (made from a Delivery Note) records the day and the
address a unit was set up, and nothing reads it back. On submit, each unit in the note gets `installed_at` (the note's
address, if it has one), `installation_date` and `installation_note` on its Serial No (`service/installation.py`; the
fields are in [Service: warranty coverage](warranty-coverage.md#service-warranty-coverage)). They are plain fields: a company that does not use Installation Notes can
type them.

- A unit installed again keeps the **later** date: a note older than the unit's record does not replace it.
- **Cancelling** the note puts back the unit's latest other submitted Installation Note for its customer, by the same rule
  (a note with no address leaves the address as it is), and clears the fields when there is none.
- A unit that **leaves the customer the note was for** loses the record: a Stock Ledger Entry of the unit (the same hook that
  restamps the coverage, `service/stock.py`) clears it when the unit is back in a warehouse or its `customer` is no longer
  the note's customer, so a unit returned to stock, or delivered to another customer, is not shown as installed at the old
  address. A unit sent in for repair without a stock movement (the RMA) keeps it.
- A record typed by hand has no `installation_note`, and nothing clears it.

**Installed Base** (Script Report, module `Hub ERP`, on Serial No). Choose a **Customer** (and, if you like, an **Item**): one row
per unit that names the customer, with Item, `Installed At`, `Installation Date`, `Warranty Status` (the Serial No's
`maintenance_status`) and, for each component the unit's coverage names, a row with its `Component`, `Covered Until` and
`Lifetime` (`coverage.resolve_many`, the same rule as `resolve`). A unit with no coverage has one row with no component.

**Service History** (Script Report, module `Hub ERP`, on Serial No). Choose a **Serial No**: a line about the unit and its
coverage today, then its events, newest day first:

| Event | Is from |
| --- | --- |
| Stock In, Stock Out | Each stock movement of the unit (the voucher is the Document: a Purchase Receipt, a Delivery Note, a Stock Entry, a return) |
| Coverage | Each submitted or voided Warranty Coverage, on its start date, with the end date of each component it names, or lifetime |
| Installed | The unit's installation record, linked to its Installation Note |
| Issue | Each Issue that names the unit in its `serial_no` (see [Service: intake and order](intake-and-order.md#service-intake-and-order)) |
| RMA | Each RMA that was not cancelled with a line for the unit, on its posting date: the line's RMA Type when the unit came back, "Replaces SN-1" when the unit went out to replace SN-1 (see [Service: RMA](rma.md#service-rma)) |
| Warranty Claim | Each Warranty Claim of the unit that was not cancelled |
| Visit | Each visit (a Task) of the unit that was not cancelled, on the day it was done (else the day it was planned, else the day it was made), with its Completion Status and the work done (see [Service: the visit](visit.md#service-the-visit)) |
| Maintenance Visit | Each Maintenance Visit that names the unit in one of its purposes, with the work done |

A user sees only the events of documents they may read: a source whose
DocType they cannot read gives nothing.

**Adding events (the hook `hub_erp_service_history`).** Each source is a function in a `hooks.py` that takes the Serial No and
returns a list of `HistoryEvent` (`hub_erp.service.types.history_event`: `when`, `kind`, and optionally `doctype`, `name`,
`status`, `detail`). hub_erp lists its own sources under the same key (`service/history_sources.py`), so a company app adds
a function and one line:

```python
hub_erp_service_history = ["acme_custom.history.shipments"]


# acme_custom/history.py
from hub_erp.service.types.history_event import HistoryEvent


def shipments(serial_no):
	rows = frappe.get_list(
		"Acme Shipment", filters={"serial_no": serial_no}, fields=["name", "ship_date", "status"]
	)
	return [
		HistoryEvent(when=r.ship_date, kind="Shipment", doctype="Acme Shipment", name=r.name, status=r.status)
		for r in rows
	]
```

Read with `frappe.get_list` (and check `frappe.has_permission` first) so the user's rights apply. List events oldest first
within a source. The report sorts by day, newest first; on one day the source that comes later in the hook list is shown
first, so a source that adds a step of the unit's life goes where that step falls (stock, coverage, installation, issues,
claims, visits).
The History card of the Customer summary does not call these functions: it reads hub_erp's own sources for all the
customer's units at once, a page at a time (`service/customer_history.py`), so a source a company app adds shows in the
report and not in that card.

**Checking it on a site.** `service/__tests__/test_live_installed_base.py` receives and delivers serial units, installs them,
returns one, and reads both reports: `bench --site erp run-tests --module hub_erp.service.__tests__.test_live_installed_base`.
