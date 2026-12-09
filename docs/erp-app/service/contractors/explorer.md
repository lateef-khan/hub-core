# The Contractor Explorer and Book visit

**The Contractor Explorer** (`/app/contractor-explorer`, roles Purchase Manager and User, Projects Manager and User, Support
Team and System Manager; in the Quality sidebar, see [Where the screens are](../../screens.md#where-the-screens-are)). Desk's page head holds the filters: Postal Code, Near (an address or postal code to measure the distance from, see
[Maps](../../maps/contractor-explorer.md#near-and-distance-in-the-contractor-explorer)),
Territory, Item (its skills count), Must Have Skill, Customer (any Customer; its preferred contractors first; Book visit opens it with the visit's own customer when
one of that customer's preferred contractors holds for the visit's area, else the visit's dealer), Labor Pricing, Hours, "Only those who serve the area", and
"Offer in Turn" Assignment Rule (rank by that rule's steps). Under them is the same Vue grid as the Item
Explorer (`public/js/contractor_explorer.bundle.js`, `public/js/contractor_explorer/`, and the shared `public/js/explorer_grid/`):
filter boxes under the text headings, a sort on Contractor, Distance, Visit Fee, Per Hour and Estimate, and rows loaded as the user
scrolls. On the page, and in the dialog, the map sits beside the list when the grid is wide enough, else above it (see [Maps](../../maps/contractor-explorer.md#near-and-distance-in-the-contractor-explorer)); beside the map the
Contractor column stays in view while the others scroll sideways. On the page a **Columns** menu hides the columns the office does not
use (the choice stays in the browser; hiding a column clears its filter and its sort). The rows are ranked by the steps of an assignment rule (`ranking.rank`, see "Assignment rules"): the rule picked, else
the rule of the visit Book visit picks for, else every step on and none leaving anyone out: the preferred contractors (of the Customer filter)
first, by their priority ("#1"), then those who serve the area, then those with every must-have skill, then those with
more of the nice-to-have skills, then by the estimate (none last), then by name. A contractor the rule's steps leave out comes
last, with why ("Left Out By the Rule"). With a Near place, or the visit's address in Book visit, the rows start with the nearest
first instead, and the map zooms to that place; the rule's order is one click away (see
[Maps](../../maps/contractor-explorer.md#near-and-distance-in-the-contractor-explorer)). The skills counted are the model's,
the Must Have Skill, and in Book visit the visit's Required Skills; "Has the Skills" marks a contractor with every must-have,
and "Lacks" names the must-haves it does not have. A contractor serves the area when the postal code starts with one of its prefixes
(the longest is shown, "serves 787"), or the territory is one of its territories or under one (the nearest is shown). A link
fills the filters: `/app/contractor-explorer?postal_code=78704&item_code=<model>`.

**Book visit.** A visit (a Task of a Warranty Claim or a Maintenance Schedule row) that is not Completed or Cancelled has a
**Book visit** button (`public/js/task.js`). It saves the visit if needed, then opens the Contractor Explorer in a dialog, with
the postal code of the visit's Service Address, its territory and its model as the filters, and the visit itself, whose Required
Skills the ranking reads (`api.picker_filters`). Each row has
a round button; the pick shows in the Picked tray's sheet with its pricing and estimate. **Book visit** does not book the visit yet: it **offers** it
to the contractor (`api.book_visit`, `offers.offer_to`). The contractor gets an Offered Assignment Offer, which it accepts or declines in
[Field Service](../field-service.md#a-contractors-field-service), and the visit's Contractor Assignment is Offered. An open offer is Withdrawn first. The offer takes the
reply time (`offer_reply_days`) of the assignment rule the visit matches (`rules.rule_for`, the rule the automatic offers use); with no matching rule the reply
time is 2 days. After a Decline or an offer that ran out: with a rule whose `offer_by_itself` is off, or with no rule, the visit goes back to a person (the Needs a
Person list); with a rule whose `offer_by_itself` is on, the rule's `offer_after_limit` decides (the next contractor, or "A person"). A visit that already has a contractor is refused: clear its Contractor first. The visit's timeline names the
person who booked it. **No contractor can take it** asks why and writes the reason instead, clearing the contractor, and the visit's Contractor Assignment is Booked by a Person.

**The job email.** Book visit sends no email. The Notification **Contractor job accepted** (document Assignment Offer, event Value Change on `status`, condition
Accepted, to `party_email`) sends the contractor the job when it accepts. Its subject is `Job: {{ doc.reference_name }}` and its message names the job
from the visit's subject. The text lives in the Notification, so a company changes it there, in the Notification list (a Notification's subject holds 140 characters, and a
migrate checks that). It is made once, turned off (`offer_notification.py`); a company turns it on in the Notification list. A site with no outgoing Email Account still accepts the offer: the framework logs the email that could not be sent in the Error Log.

**The calls** (`service/contractors/api.py`). `find_contractors(filters, start, page_length, sort_by, sort_order)` and
`get_columns()` let in a user who may read Suppliers or may edit Tasks: the person who books a visit has Projects User, not a
buying role. `book_visit(task, contractor | no_contractor_reason)` needs write on the visit and refuses a Supplier outside the
contractor group or a disabled one. `picker_filters(task)` needs read on the visit. `rule_query` is the search of the
explorer's Assignment Rule filter: it lists the names of the "Offer in Turn" rules to contractors to anyone who may open the
Contractor Explorer page, since only a System Manager may read Assignment Rule. `contractor_group()` and
`is_contractor_group(group)` answer any Desk user: the forms that need them are opened by people who may not read Support
Settings.
