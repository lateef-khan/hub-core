# The Purchase Order

**The Purchase Order** (`purchase_order.py`). When a contractor accepts, the ERP makes a native **Purchase Order** and submits it at once, as
Administrator, and the visit's timeline says "Purchase Order PUR-ORD-... was made for <contractor>, who accepted the visit". The order is a record of what was agreed, not a payment: the contractor is paid on
the Purchase Invoice made from it (see "The Purchase Invoice" below). It is not emailed; the contractor reads it on the Purchase Orders portal row, which opens Hub Core's Purchase Orders page ([Purchase Orders and Purchase Invoices](../contractor-money.md)). The Assignment Offer keeps its
name in `purchase_order`.

- **Lines.** By the contractor's labor pricing (`pricing.order_lines`): *Flat per visit*, the Visit fee Item once; *Per hour*, the Labor hour Item for the offer's estimated hours; *Visit fee + per hour*, both. Each is at the
  price on the contractor's Price List, and a price made for that contractor wins over a general one (the same prices as the estimate the contractor saw). Extras such as distance or parking are lines the office adds to the invoice.
- **Estimated hours.** Each offer has its own (`estimate_hours`). They start from Support Settings (`contractor_estimate_hours`), or from the Hours of the Book visit picker. Until the contractor answers, the office can
  change them with **Change Hours** on the Assignment Offer (`offers.set_estimate_hours`; needs write on the visit). They count only for the hourly pay types, and the pay estimate the contractor sees before an Accept uses them.
  A rule's own offer may not be given hours whose estimate passes the rule's `max_estimate`; an offer a person booked (`booked_by`) may. The real hours replace them when the office approves the result (see "Result review").
  An offer made before this field existed counts the hours of Support Settings.
- **Company, project, cost center.** The visit's company (blank: the default) and project, and the default cost center. The order is wanted by the visit's planned end, else its planned start, never before today.
- **No price.** A contractor with no pay type, or with no price on its Price List for what the pay type needs, cannot accept online: the Accept is refused with "This job cannot be accepted online. Please call the
  office.", the offer is Withdrawn, and the visit goes on the Needs a Person list. This holds for Field Service, the signed links and the office's Accept button.
- **All or nothing.** The order is made before the offer or the visit is written, in the same request. An order the ERP refuses (for instance a disabled Item) shows its error and leaves the offer Offered and the visit as it was.
- **A visit that leaves the contractor.** When the visit is saved as Cancelled, or its Contractor is changed or cleared, the order of each contractor that lost it is cancelled if no Purchase Invoice is on it; otherwise it stays
  and the visit's timeline says so. An order the ERP will not cancel (Closed, On Hold, a payment linked to it) also stays, and the timeline gives the reason; the visit's save never fails because of the order. A visit given to a contractor on its form (`record_booking`) has no order, since nothing was agreed through an offer. A second visit is a new visit, a new offer and a new order, which the office books after reviewing the first.
