# Service: warranty coverage

The first part of the service side (warranty, warranty claims, field service, RMA). A company starts from it
and adds its own rules. ERPNext keeps a unit's warranty in two dates on the **Serial No**, and they do not
last: any return erases them, a second delivery starts them again, and nothing records an extended warranty.
So the coverage is its own record, a submitted **Warranty Coverage**, and the Serial No's fields are only a
copy of it. ERPNext's own Warranty Claim reads that copy and keeps working. No ERPNext field is hidden or
changed. Its DocTypes and reports are in the module **Hub ERP**, with the rest of the app; its screens are rows in
ERPNext's Quality, Stock and Setup sidebars (see [Where the screens are](../screens.md#where-the-screens-are)).

**Warranty Coverage** (submittable, `WC-.YYYY.-`). Submit makes it active; cancel voids it, with a reason; a submitted
coverage is never deleted (see "Drafts" below), and Amend works.

| Field | Is |
| --- | --- |
| `serial_no`, `item_code`, `customer` | The unit, its product and its owner. A coverage is for one unit; it cannot be submitted without `serial_no` |
| `coverage_item` | What gives the coverage: the product itself for its standard warranty, or the plan Item that was sold. The Item Group of a plan Item is its type, so there is no list of types |
| `use` | The Warranty Use the `coverage_item`'s terms are read for (see "Warranty components" below). Empty: the use for the customer's Customer Type, else the first use its terms name; for a dealer (a Customer in the dealer group), always the first use |
| `start_date` | The day the coverage starts |
| `components` | Table of **Warranty Coverage Component**: `component`, `end_date`, `lifetime`. Until when the coverage covers each component of the unit; a row with no `component` covers the whole unit. Filled when empty from the `coverage_item`'s terms for the `use`, counted from `start_date`. A coverage with no component row is refused |
| `source_doctype`, `source_name` | The Delivery Note, Sales Invoice or other document that made it. Empty: made by hand |
| `source_detail` | Read-only: the line of that document that made it (a Delivery Note Item or Sales Invoice Item name, like ERPNext's `so_detail`). A credit note row's `sales_invoice_item` is matched against it |
| `status` | Read-only: Active until the latest end date of all its components has passed, then Expired (the daily job); a lifetime component keeps it Active. Void after a cancel |
| `void_reason` | Needed to cancel: type it on the submitted coverage, save, then cancel. `coverage.void` sets it for you. A draft has none, so an amended coverage asks for a new reason |

**Custom fields** (made by `service.apply.apply_service_fields` on every install and migrate; a second run changes nothing):

| Where | Field | Is |
| --- | --- | --- |
| Item, Sales tab, after `max_discount` | `is_warranty_plan` (Check) | An extended warranty plan, sold on a Sales Invoice. Its coverage is its own Warranty Terms: component by component, days or lifetime, per use, as **totals from the start of the unit's warranty**, not extra days. A plan with no terms gives no coverage |
| Sales Invoice Item, after `item_name` | `covers_serial_no` (Link Serial No), and a hidden `is_warranty_plan` | The unit a plan line covers |
| Support Settings, section "Warranty and Service" | `warranty_starts_on` (Delivery date, the default, or Invoice date) | Which document starts a standard warranty. The default goes in only where nobody saved the setting |
| Company, after `default_expense_account` | `warranty_expense_account` (Link Account, Expense) | Where the cost of parts given under warranty is posted. Nothing reads it yet |
| Serial No, after `customer` | `installed_at` (Link Address), `installation_date` (Date), `installation_note` (Link Installation Note, read-only) | Where and when the unit was installed (see [Service: installed base](installed-base.md#service-installed-base)) |
| | `dealer` (Link Customer, label "Sold Through"), `shipped_on` (Date) | The dealer the unit was sold through, and the day it left the company (see [Service: dealers](dealers.md#service-dealers)) |
| Support Settings, section "Warranty and Service" | `unlisted_parts_component`, `free_replacement_component` (Link Warranty Component) | **Component for Unlisted Parts**: covers a claim part whose Item is in no component (empty: not covered, the approver's override applies). **Component for Free Replacement**: an RMA replacement is free while this component covers the old unit (empty: while any component covers it) |
| Support Settings, section "Dealers" | `dealer_group` (Link Customer Group) | Who the dealers are (see [Service: dealers](dealers.md#service-dealers)) |
| Item, Sales tab, after `is_warranty_plan` | `warranty_terms` (Table of **Item Warranty Term**), in a section "Warranty Terms" | The Item's warranty, component by component (see "Warranty components") |

**Warranty components** (`service/terms.py`, `rule.py`). A warranty covers the parts of a unit on different terms: three years of
parts, two of labor, the frame for life. Hub Core keeps that as a generic structure; which components and uses there are is a
company's data.

| DocType | Is |
| --- | --- |
| **Warranty Component** (`component_name`, `items`, `item_groups`) | One part of a unit a warranty covers on its own terms (a frame, a motor, a battery...). Hub Core names none: a component is the company's data, and a component lists the Items it covers, spare parts or a service Item such as the labor, in **Items** and **Item Groups** (see "The parts of a component") |
| **Warranty Component Item** (rows of `items`) | `item_code`, `item_name` (fetched), `is_excluded` |
| **Warranty Component Item Group** (rows of `item_groups`) | `item_group`, `is_excluded` |
| **Warranty Use** (`use_name`, `customer_type`) | How a unit is used when the terms differ by use, such as home or business use. `customer_type` (Company, Individual or Partnership, as ERPNext's Customer Type) is the buyer this use is for. Hub Core makes none |
| **Item Warranty Term** (rows of Item `warranty_terms`) | `component`, `use` (empty: any use), `days` (Int) or `lifetime`. A component has one row for each use and one for any use (`terms.check_terms`, a `validate` hook of Item) |

- **The terms of a use** (`rule.terms_of`). A coverage for a use takes that use's rows and, for a component the use has no row of
  its own for, the row for any use. A use's row with 0 days takes the component out of that use. With no use given (a delivery, an
  invoice, a plan, another system), the coverage takes the use whose `customer_type` is its customer's Customer Type
  (`rule.use_for`), else the first use the table names. A coverage for a dealer (a Customer in the dealer group, see [Service:
  dealers](dealers.md#service-dealers)) takes the first use the table names, whatever the dealer's Customer Type is: a dealer resells the unit, so it is not the
  user. A delivery or an invoice to a dealer makes no coverage; the owner's coverage starts when they register the unit, with the
  use they pick. A coverage made for a dealer (a plan sold to a dealer, or one made by hand) keeps the first use and stays the
  dealer's when the owner registers. The Register dialog asks for the use.
- **An Item with no terms** gives ERPNext's own `warranty_period` to the **whole unit**, as plain ERPNext does: the coverage has one
  Components row with no component. Such a row covers every component, so a claim line or the labor is covered while it lasts. A
  warranty plan (`is_warranty_plan`) with no terms gives no coverage: a plan's coverage is its terms.
- **Components are rows.** A coverage keeps no end date of its own: what it says is what its Components rows say. Every reader
  (claims, Send items, billing, RMA, the history, the reports) reads those rows, and no code names a component. The Serial No copy
  reads all of a coverage's components (see below). A lifetime component has no end date and covers while the coverage is not void.
- **The answer** (`coverage.resolve`) lists each component the coverage names with its own date, or lifetime, in the order the
  coverages list them (no component comes first). Two coverages never add up: per component the latest end wins, and lifetime wins
  over any date. `rule.covers(answer, component)` asks whether a component is covered: it is named and covered, or the whole unit is.
- **The coverage view** (`coverage.view`, drawn by `public/js/service_coverage.js`) is the same on the Issue, the Warranty Claim, the
  Warranty Coverage form and the Register dialog. First one short status line with a coloured dot: "Covered" (every component),
  "Partly covered: 6 of 8 components" or "Not covered". Under it a frappe-ui list (`frontend/src/pages/coverage_list/`, see [The
  frappe-ui pages](../frappe-ui-pages.md#the-frappe-ui-pages-frontend)), one row per component ("Whole unit" for a row with no component): Component, Covered until ("Lifetime" for life), Days left and Status, a badge (Covered green,
  Lifetime blue, Ended grey); an ended row is grey, and the covered rows come first. On the claim the list is folded under
  "See components". Days left counts from today, whatever day the status is for, to the covered-until day, that day counted (1 on
  the last day); it is empty for life and a dash when today is past that day, so a claim's row can say Covered with a dash. On a
  phone a long component name is cut short, never gone; the other columns keep their width. Facts about a unit are label and value lines, and each
  warning is its own yellow alert (`unit_facts_html`). The Warranty Coverage form shows what that one coverage says
  (`coverage.coverage_view`); one that starts on a day to come shows what it will say on its first day, and a voided one shows
  "Not covered".
- **The sentence** (`claims.coverage_line`) says the same in words, for an RMA line and a company app: "Frame: lifetime. Motor covered until
  01-05-2029. Battery coverage ended on 01-05-2026."
- **A claim line** is covered by its Item's component (see "The parts of a component"): the component that lists the Item, else
  Support Settings' **Component for Unlisted Parts**, else none. It is covered when the unit's coverage names that component and
  covers it, or covers the whole unit. It starts Covered as that says, and a Covered line the coverage does not cover needs the
  approver's override (see [Service: the warranty gate](warranty-gate.md#service-the-warranty-gate)). Send items prices its lines
  by the same rule. The **labor** is the Labor Item of Support Settings, covered by the same rule (a component that lists it):
  visit time is not billable while it is covered.
- **The parts of a component** (`service/components.py`, the rule in `component_rule.py`). A component lists the Items it covers
  (spare parts, or a service Item such as the labor) as ERPNext's Pricing Rule does, in two tables, **Items** and **Item Groups**,
  each row with **Is Excluded**. An Item listed in a component's Items is in that component, whatever its group. Else it is in the
  component that lists its Item Group or a group above it, unless that component excludes the Item, its group or a group above
  it. An Item in no component is covered by Support Settings' Component for Unlisted Parts, or not covered when that is blank, so
  the list can be filled bit by bit. An Item is in **one** component at most: the save of a component is refused when it would
  list an Item another component lists, or an Item Group another component reaches (the same group, or one above or below it
  that is not excluded), and the message names the other component. No field is added to Item.
- **Known limit: the Serial No copy.** ERPNext keeps one `warranty_expiry_date` on a Serial No. It is one date for all
  components (see **The Serial No copy** below): the latest end of any component, and a coverage with a component for life is
  copied as its start date plus 365000 days, so the unit stays Under Warranty; ERPNext's one date cannot say which component. The
  coverage view says it.

**What makes and voids coverage** (`service/sales.py`):

- A **Delivery Note** makes one standard coverage for each serial it delivers whose Item gives a warranty (terms, or a warranty period), when `warranty_starts_on` is Delivery date. A **Sales Invoice** that updates stock does the same. A Sales Invoice
  that does not update stock does it for the serials on the Delivery Notes it bills, when the setting is Invoice date (a line
  billed for part of a Delivery Note line takes that many units, the ones without coverage first). With Invoice date, a Delivery
  Note made from an invoice billed before it makes the coverage of those lines, from that invoice's posting date. Otherwise the
  start is the posting date of the document that makes it. The parts of a Product Bundle (Packed Items) count.
- A document **to a dealer** (a Customer of the dealer group) makes no standard coverage: the warranty starts when the end customer
  registers the unit. What it writes on the unit is in [Dealers](dealers.md).
- A **plan line** (an Item with `is_warranty_plan`) on a Sales Invoice makes a plan coverage of the unit in `covers_serial_no`, or,
  when that is empty, of the one unit on the invoice. It starts when the unit's standard warranty started (else on the invoice
  date). With no unit, or with more than one, it is a **draft** with no serial for a person to finish. One plan line covers one unit:
  sell two plans as two lines.
- The unit is covered until the **latest** end date of its coverage. Two coverages never add up.
- A **sales return** (a Delivery Note return, or a Sales Invoice return that updates stock) voids every coverage of the
  units it takes back, standard and plan (Q7 of the design: a refund ends the coverage). A credit note for a plan line voids the plan coverage
  that line made: a credit row's `sales_invoice_item` (ERPNext fills it when the credit note is made from the invoice) is the
  coverage's `source_detail`. A credit row with no `sales_invoice_item` (a credit note typed by hand) refunds **every** plan of
  that Item on the invoice, whatever unit it covers.
  A unit that was not returned keeps its coverage when it changes hands: coverage follows the serial (a support user moves it on purpose with "A second owner", below).
  Cancelling the return does not bring the coverage back; amend the voided coverage.
- **Cancelling** a Delivery Note or a Sales Invoice voids the coverage it made. The desk's "Cancel All" dialog leaves Warranty
  Coverage out (`auto_cancel_exempted_doctypes`), since the cancel voids it with a reason.
- **Drafts.** A submitted coverage is never deleted; it is voided with a reason. A *draft* coverage never became coverage: when
  its document is cancelled, or a credit note refunds its plan line (by the same rule as above, so a row with no
  `sales_invoice_item` takes every draft of that plan on the invoice), the draft is deleted. Frappe keeps it in **Deleted
  Document**, where it can be restored.
- A coverage is made by the system whatever the user's rights are, so a Stock User's delivery still makes it.

**The Serial No copy** (`coverage.restamp`). After every coverage change, after every Stock Ledger Entry of the serial (a
`doc_events` hook on Stock Ledger Entry, which runs after ERPNext's own update of the Serial No), and in a daily job
(`coverage.restamp_all`, which also ends the coverage whose last day has passed), the Serial No gets
`warranty_expiry_date` (the latest end date of any component of its submitted coverage; a coverage with any component covered for life counts as its start date plus 365000 days, so the unit stays Under Warranty, while the coverage rows keep the real lifetime; empty when none is left), `maintenance_status` (by
ERPNext's own rule, so it is never blank or stale) and `customer` (the customer of the coverage that started last). A unit that has
never had a coverage is left as ERPNext has it, so units delivered before this app was installed keep their dates. `modified`
of the Serial No does not change. So a unit that is received into stock and sent back (ERPNext erases its dates on any move that is not a
delivery) gets its dates back.

**The API for a company app** (`hub_erp.service.coverage`):

| Function | Does |
| --- | --- |
| `resolve(serial_no, on_date=None)` | A `CoverageAnswer`: `components` (a `ComponentAnswer` for each component the coverage names: `component`, `covered_until`, `covered`, `lifetime`; `component` is None for the whole unit), `any_covered`, and the names of the coverages that cover it (`coverages`). Only submitted coverage that has started counts. Every screen uses this one rule |
| `register(*, coverage_item, start_date, serial_no=None, customer=None, source_doctype=None, source_name=None, source_detail=None, submit=True, use=None, components=None)` | Makes a coverage and returns its name, for example from the sync of another system's invoices. `components` are its Components rows (`component`, `end_date`, `lifetime`); with none, the Item's terms for `use`. With `submit=False` it stays a draft |
| `view(answer)` | What the coverage screens draw of an answer: `status` (covered, partly or none), `covered`, `total` and `rows` (`component`, `covered_until` as an ISO date, `covered`, `lifetime`, `days_left` counted from today, None for life or when ended today), the covered rows first |
| `void(name, reason)`, `void_serial(serial_no, reason)`, `void_by_source(source_doctype, source_name, reason, coverage_item=None, source_detail=None)` | Cancels coverage with a reason. `void_by_source` also deletes the matching drafts |
| `move(from_serial, to_serial, reason, source_doctype=None, source_name=None)` | A replacement unit takes over the coverage of the unit it replaces, with the **same use and end dates**, component by component; the old coverage is voided. The new coverage's source is the given document (empty when none). When an earlier move with the same `reason` already voided the old coverage, the new unit takes that voided coverage's dates (it stays voided). The RMA uses it (see [Service: RMA](rma.md#service-rma)) |
| `transfer(serial_no, to_customer, reason)` | The unit's coverage follows it to its new owner, with the **same dates**: each submitted coverage is made again for `to_customer` (same Item, use, start and end dates for each component, and source) and the old one is voided with "Transferred to <customer>: <reason>". A voided coverage stays voided. See "A second owner" |

**A second owner** (`service/transfer.py`, `public/js/serial_warranty.js`). A unit that was resold or given away is the new owner's to
use, and a support user decides what happens to its warranty. Both actions are on the Serial No form under **Warranty**, ask for a reason,
and need the right to change the Serial No and to cancel a Warranty Coverage, and to create one for a transfer (Stock Manager, Sales Manager and
System Manager have them, and Support Team has them on Warranty Coverage; the right to change a Serial No is the company's to give its service staff, see [Rights by screen](rights-by-screen.md)). The reason stays in the voided coverage's Void Reason and in a Comment on the Serial No.

| Button | Does |
| --- | --- |
| Transfer to New Owner (`transfer_unit(serial_no, to_customer, reason)`) | The unit's `customer` becomes the new owner, and its coverage follows with the same dates (`coverage.transfer`). The old owner's installation record is dropped, as for any unit that leaves the customer of its Installation Note. The unit keeps its `dealer`. A unit that has no coverage left (it was voided, or never had one) only changes owner. Refused: a unit with no owner (register it instead), a unit still in stock, the owner it has already |
| Void Warranty (`void_warranty(serial_no, reason)`) | Voids every submitted coverage of the unit, standard and plan. The unit keeps its owner and has no warranty. Refused when it has none. Shown only while the Serial No has a warranty end date |

Neither action brings a voided coverage back: to give a unit a warranty again, register it again or make a Warranty Coverage by hand.

**Permissions.** Warranty Coverage may be read by Stock User, Sales User and Maintenance User, and created, changed,
submitted and cancelled by System Manager, Stock Manager, Sales Manager and Support Team. Warranty Component and Warranty Use may be
read by Stock User, Sales User, Maintenance User and Support Team, and kept by System Manager and Item Manager.
