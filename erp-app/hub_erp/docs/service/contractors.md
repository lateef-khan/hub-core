# Service: contractors

A **contractor** is an outside company sent to repair a unit: a Supplier in the **contractor group** of Support Settings
(or in a group under it). It needs no Desk login. Its people sign in to [Field Service](field-service.md#a-contractors-field-service) as website users that the office adds to the Supplier's Portal Users. ERPNext's own Supplier keeps everything else: its address, contacts, Price
List and purchase invoices.

**Custom fields** (made by `service.apply.apply_service_fields` on every install and migrate; a second run changes nothing):

| Where | Field | Is |
| --- | --- | --- |
| Supplier, section "Contractor", after `image` (shown only for a Supplier of the contractor group, `public/js/supplier.js`) | `postal_code_prefixes` (Small Text) | The area it serves: a visit whose postal code starts with one of these, separated by commas or spaces, is in it. Spaces and case do not count |
| | `contractor_territories` (Table MultiSelect of ERPNext's Territory Item) | The area too: a visit in one of these territories, or in one under it |
| | `contractor_skills` (Table MultiSelect of `Contractor Skill`, a Link Service Skill) | What it can do, such as the models it is certified to repair |
| | `labor_pricing` (Per hour, Flat per visit, Visit fee + per hour) | How it charges. The company picks it for each contractor |
| Task (the visit), after `territory` | `contractor` (Link Supplier) | The contractor that takes the visit. Filled by Book visit; the field offers only the contractor group |
| | `no_contractor_reason` (Small Text) | Why no contractor takes it. Shown while there is no contractor |
| | `dealer` (Link Customer, from the unit's `Serial No.dealer` when empty) | The dealer of the unit. Its preferred contractors rank first when none of the visit's own customer's hold for the visit's area |
| | `assignment_status` (Offered, Accepted, Needs a Person, Booked by a Person; read only) | Where the offers of an assignment rule stand. Blank: no rule offered it, or the visit closed before a contractor took it |
| | `assignment_note` (Small Text, read only) | Why the visit needs a person |
| | `contractor_hours` (Float), `other_parts_used` (Small Text), `customer_not_present` (Check), `not_present_reason` (Small Text) | What the contractor writes in Field Service's Finish form besides Work Done and the signature (see [Field Service](field-service.md#a-contractors-field-service)) |
| | `contractor_email` (Data, from the contractor's `email_id`, read only), `review_note` (Small Text, read only) | Where the contractor's Notifications go, and why the office sent a result back (see "Result review") |
| | `required_skills` (Table of `Required Skill`: a Service Skill and Must have or Nice to have) | The skills a contractor needs for the visit. Its model's skills are added (see "Skills") |
| Support Settings, section "Contractors" | `contractor_group` (Link Supplier Group) | Who the contractors are |
| | `contractor_visit_fee_item`, `contractor_labor_hour_item` (Link Item) | The two service Items whose prices are a contractor's fee for one visit and its rate for one hour |
| | `contractor_estimate_hours` (Float, default 1) | The hours of a visit an estimate counts, and the hours a new offer starts with. The person who books can change them, and so can the office on the offer until the contractor answers |
| | `contractor_model_skill_importance` (Must have, Nice to have; default Nice to have) | How much a visit needs its model's skills |
| Customer, section "Preferred Contractors", at the end of the form | `preferred_contractors` (Table of `Preferred Contractor`: a contractor, a priority, 1 first, and an optional area of postal code prefixes or a territory) | The contractors this customer wants its visits to go to first. A row with an area holds only for a visit in it |

**The starting setup** (`service/contractors/seeds.py`): the Supplier Group **Contractors** and the non-stock Items **Visit fee**
(Nos) and **Labor hour** (Hour, in the Item Group Services), named in the three settings. Site setup makes them right after the wizard (`service.apply.seed_service`); a migrate runs them again, with no change when they are there. Each is made once, the first time its
setting has never been saved, and only once ERPNext's setup has made the root Supplier Group and the Item Group Services. A
setting the company cleared stays clear.

**Labor pricing.** The amounts are not fields of their own. They are the buying prices of the two Items on the contractor's
Price List (the Supplier's `default_price_list`), so the purchase invoice of the visit uses the same prices. An Item Price made
for that supplier wins over one for every supplier, and only a price valid today counts (`pricing.choose_price`). The estimate of
one visit (`pricing.estimate`):

| Labor pricing | Estimate |
| --- | --- |
| Per hour | hours × the Labor hour price |
| Flat per visit | the Visit fee price |
| Visit fee + per hour | the Visit fee price + hours × the Labor hour price |

A pricing that is not set, or an amount it needs that has no price, gives no estimate.

**Skills.** A skill (the DocType `Service Skill`, module Hub ERP) is the company's: a model a contractor is certified to repair
is one kind, a trade or a language is another. A skill with an **Item** (Link Item) is a model skill: a visit of that Item, or of a
variant of that template, needs it. A contractor has skills (Supplier `contractor_skills`). A visit needs skills, each a **Must
have** or a **Nice to have** (Task `required_skills`). A new visit, or one whose model changes, gets its model's skills, with the
importance of Support Settings (`visit_skills.add_model_skills`, Task `validate`); a skill a person took out stays out until the
model changes again. A contractor lacks the must-haves it does not have, and has the nice-to-haves it has (`skills.fit`).

**The Contractor Explorer** (`/app/contractor-explorer`, roles Purchase Manager and User, Projects Manager and User, Support
Team and System Manager; in the Quality sidebar, see [Where the screens are](../screens.md#where-the-screens-are)). Desk's page head holds the filters: Postal Code, Near (an address or postal code to measure the distance from, see
[Maps](../maps.md#near-and-distance-in-the-contractor-explorer)),
Territory, Item (its skills count), Must Have Skill, Customer (any Customer; its preferred contractors first; Book visit opens it with the visit's own customer when
one of that customer's preferred contractors holds for the visit's area, else the visit's dealer), Labor Pricing, Hours, "Only those who serve the area", and
"Offer in Turn" Assignment Rule (rank by that rule's steps). Under them is the same Vue grid as the Item
Explorer (`public/js/contractor_explorer.bundle.js`, `public/js/contractor_explorer/`, and the shared `public/js/explorer_grid/`):
filter boxes under the text headings, a sort on Contractor, Distance, Visit Fee, Per Hour and Estimate, and rows loaded as the user
scrolls. On the page, and in the dialog, the map sits beside the list when the grid is wide enough, else above it (see [Maps](../maps.md#near-and-distance-in-the-contractor-explorer)); beside the map the
Contractor column stays in view while the others scroll sideways. On the page a **Columns** menu hides the columns the office does not
use (the choice stays in the browser; hiding a column also clears its filter and its sort). The rows are ranked by the steps of an assignment rule (`ranking.rank`, see "Assignment rules"): the rule picked, else
the rule of the visit Book visit picks for, else every step on and none leaving anyone out: the preferred contractors (of the Customer filter)
first, by their priority ("#1"), then those who serve the area, then those with every must-have skill, then those with
more of the nice-to-have skills, then by the estimate (none last), then by name. A contractor the rule's steps leave out comes
last, with why ("Left Out By the Rule"). The skills counted are the model's,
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
[Field Service](field-service.md#a-contractors-field-service), and the visit's Contractor Assignment is Offered. An open offer is Withdrawn first. The offer takes the
reply time (`offer_reply_days`) of the assignment rule the visit matches (`rules.rule_for`, the rule the automatic offers use); with no matching rule the reply
time is 2 days. After a Decline or an offer that ran out: with a rule whose `offer_by_itself` is off, or with no rule, the visit goes back to a person (the Needs a
Person list); with a rule whose `offer_by_itself` is on, the rule's `offer_after_limit` decides (the next contractor, or "A person"). A visit that already has a contractor is refused: clear its Contractor first. The visit's timeline names the
person who booked it. **No contractor can take it** asks why and writes the reason instead, clearing the contractor, and the visit's Contractor Assignment is Booked by a Person.

**The job email.** Book visit sends no email. The Notification **Contractor job accepted** (document Assignment Offer, event Value Change on `status`, condition
Accepted, to `party_email`) sends the contractor the job when it accepts. Its subject is `Job: {{ doc.reference_name }}` and its message names the job
from the visit's subject. The text lives in the Notification, so a company changes it there, in the Notification list (a Notification's subject holds 140 characters, and a
migrate checks that). It is made once, turned off (`offer_notification.py`); a company turns it on in the Notification list. A site with no outgoing Email Account still accepts the offer: Frappe logs the email that could not be sent in the Error Log.

**The calls** (`service/contractors/api.py`). `find_contractors(filters, start, page_length, sort_by, sort_order)` and
`get_columns()` let in a user who may read Suppliers or may edit Tasks: the person who books a visit has Projects User, not a
buying role. `book_visit(task, contractor | no_contractor_reason)` needs write on the visit and refuses a Supplier outside the
contractor group or a disabled one. `picker_filters(task)` needs read on the visit. `rule_query` is the search of the
explorer's Assignment Rule filter: it lists the names of the "Offer in Turn" rules to contractors to anyone who may open the
Contractor Explorer page, since only a System Manager may read Assignment Rule. `contractor_group()` and
`is_contractor_group(group)` answer any Desk user: the forms that need them are opened by people who may not read Support
Settings.

**Assignment rules.** An offer rule is Frappe's own **Assignment Rule** (`/app/assignment-rule`, in the Quality sidebar's
Setup; System Manager only, as Frappe made it) with the rule type **Offer in Turn** and Offer To **Supplier**
(`service/offer_rules/`, `assignment_rule.py`, `rules.py`). It says how the contractors of a visit are ranked and whether the
visit is offered by itself. Hub Core adds the rule type with a Property Setter (Frappe's own types, then "Offer in Turn",
written again on each migrate) and the fields below as Custom Fields, made on each migrate.

| Part | Fields |
| --- | --- |
| Applies to | Frappe's `document_type` (Task for a contractor), `disabled`, `priority`: a visit takes the enabled rule of the highest priority whose conditions it meets; two of the same priority go by name |
| Conditions (blank: every visit) | Frappe's **Assign Condition**, optional for an offer rule; besides the visit's own fields it may use `value("Item", item_code, "brand")` to read another record and `is_under("Territory", territory, "West")` for a tree (`offer_rules/conditions.py`). Then the section **Contractors**: `offer_brand` (of the visit's model, or of its template), `offer_item_group` (the model is in it or under it), `offer_territory` (the visit is in it or under it), `offer_needs_dealer` |
| Who | `offer_party_type` (Supplier: the enabled Suppliers of the contractor group; an Accept writes the visit's `contractor`) |
| Ranking (section **Ranking**, each step on or off, in this fixed order, then by name) | `use_preferred` (the preferred contractors of the visit's customer, else of its dealer, first, `rules.preferred_party`), `use_area` (those who serve the area next) with `area_required` (leave out those outside the area, not a preferred one) and `postal_prefix_length` (how many characters of the visit's postal code are compared; 0: all), `use_skills` (every must-have skill first, then more nice-to-have skills) with `must_have_required` (leave out those who lack a must-have), `use_price` (the lower estimate next) with `max_estimate` (leave out an estimate above it; 0: no limit). A new rule has the four steps on and nothing left out |
| Offer the job by itself | `offer_by_itself`; `offer_preferred` (to a preferred contractor), `offer_others` (to the others), `offer_skill` (the others only with this skill); `offer_reply_days` (default 2); `offer_after_limit` (Next in turn, the default, or A person); `offer_max_offers` (default 3) |

**Frappe does not run an offer rule.** Frappe runs every enabled Assignment Rule of a record's DocType on each save, and
that run would stop at the visit's first ToDo and close or open again every ToDo of the visit, the technician's too. Hub
Core's class extension of Assignment Rule (`offer_rules/offer_rule.py`, `hooks.py` `extend_doctype_class`) says an offer rule
does not apply today, so Frappe skips it. Hub Core runs it instead (`offer_rules/runner.py`): on each save of a record whose
DocType has an enabled offer rule (the `"*"` `on_update`), and each hour for the reply time. The live test
`offer_rules/__tests__/test_live_offer_rule.py` runs Frappe's real save with an offer rule on, so a Frappe update that
renames the methods the extension changes fails it. The extension also requires Assign Condition and Assignment Days of
Frappe's own rule types on the server, as Frappe's form does, since the Property Setters that free an offer rule of them
work in the browser only.

**Offers** (`offers.py`, `offer_flow.py`). When a visit (a Task of a claim or a schedule row) with no contractor and no
Contractor Assignment is saved and its rule offers by itself (`offers.start`, from the runner), whatever ToDos it has, the **merged job** (see [Merged jobs](../merged-jobs.md);
short queue) after the save offers it to the best-ranked contractor the rule may offer it to. Many saves at once share one
running job and one waiting job. If the job queue Redis loses its list, staff book the visit from the Needs a Person list. The offer is an **Assignment Offer** (`OFFER-#####`; the job as a reference, the party type Supplier and the contractor as the party, its
`party_email` from the Supplier's own Email Id (of its primary contact), the rule, Offered, Accepted, Declined, Expired or Withdrawn,
sent on, reply by, the person who booked it, its estimated hours and, once accepted, its Purchase Order), and the visit's Contractor Assignment is Offered. The offer record is the channel; this code sends no
email. The visit's Connections list its offers, and so does the Assignment Offer list (in the Quality sidebar).

The contractor answers in one of three ways, all through the same answer (`offers.answer`), with the same checks: the offer
must still be Offered and before its reply time.

- In [Field Service](field-service.md#a-contractors-field-service), on the **Offers** tab (`offer_portal.my_offers`, `answer_offer`).
- Staff who hear the answer by phone press **Accept** or **Decline** on the Assignment Offer form (`answer_by_staff`; needs
  write on the visit).
- The contractor opens a signed link (see "The links"). The Notification **New contractor offer** (document Assignment
  Offer, event New, channel Email, to `party_email`, for a Supplier's offer) emails the visit's subject, the reply time, both links, from
  the Jinja method `contractor_offer_links(doc)` (`hooks.py` `jinja`), and an "Open in Field Service" link to the Offers tab. It is made once, turned off
  (`offer_notification.py`); a company turns it on, and changes its text, in the Notification list. It is sent for every new offer, a rule's or the office's.

The office takes an open offer back with **Withdraw** on the Assignment Offer form (`withdraw_by_staff`; needs write on the visit): the offer is Withdrawn, and the
visit goes on the Needs a Person list. The office hears of an Accept or a Decline in the visit's timeline (a comment, with the contractor's reason for a Decline). A
company that wants a bell or an email as well adds an ERPNext **Notification** on Assignment Offer (for instance event Value Change on `status`); this app ships
none for that.

Then:

- **Accept** makes the contractor's Purchase Order first (see "The Purchase Order"), then writes the contractor on the visit; its Contractor Assignment is Accepted, and the Notification "Contractor job accepted", once a company turns it on, emails the job. The
  answer saves the offer (not a direct write), so a Notification on an Assignment Offer sees it. The contractor then picks the day of the visit in Field Service.
- **Decline** sends the visit to the next contractor at once. The contractor may give a reason (Too far, Too busy, No skill, Price, Other) and a note, kept in
  the offer's Note and on the visit's timeline.
- No reply by the reply time: the hourly job (`expire_offers`) makes the offer Expired, and the visit goes to the next
  contractor, or, when the rule says "A person", onto the Needs a Person list.
- After the rule's most offers, or when no contractor is left that the rule may offer it to, the visit goes onto the **Needs a
  Person** list: its Contractor Assignment is Needs a Person, with why in its Assignment Note. The Service Desk shortcut
  "Visits that need a person" counts and opens them. A person offers it to a contractor with Book visit.
- Book visit with "No contractor can take it" withdraws an open offer, and the visit's Contractor Assignment is Booked by a Person, so no rule offers it
  again. Book visit with a contractor withdraws an open offer and makes the office's own offer (see "Book visit"). The offers of the office count toward the
  rule's most offers, and their contractors are not offered the visit again, like a rule's.
- A visit saved with a new contractor (the Contractor field of its form) records an **Accepted** offer to that
  contractor (`offers.record_booking`, once per contractor and visit), so every contractor that was given the visit has
  an Accepted offer however it got it. Field Service reads them to show a visit taken away as Cancelled. The Notification
  **New contractor offer** is made with the condition `doc.status == "Offered"`, so a booking sends no Accept link. A booking
  has no reply time, so it is no offer: it does not count toward the most offers, and a visit whose contractor is
  cleared is offered again. A site with bookings, or the Notification, from before PR 2 needs a one-time update by
  hand (an Accepted offer for each visit booked to a contractor, the condition on the Notification): no migration code is
  shipped. Likewise a site that made "New contractor offer" before it got its Field Service link keeps its old text: add
  the link by hand in the Notification list.
- A visit saved with a contractor, or as Completed or Cancelled, another way (on its form) withdraws its open offers, with
  why in the offer's note (Task `on_update`). An Offered or Needs a Person visit leaves those lists: with a contractor its
  Contractor Assignment is Booked by a Person, and finished with none it is blank, with why in its Assignment Note. An answer to an offer whose visit already has a contractor or is finished
  changes nothing on the visit and withdraws the offer; the link or the button says the offer is closed.
- A Withdrawn offer was not the contractor saying no. It does not count toward the rule's most offers, and its contractor
  may be offered the visit again. A finished visit that is opened again (blank Contractor Assignment) goes on with its
  offers: its Declined and Expired offers still count toward the most offers and their contractors are not offered it
  again, so it may go straight back to the Needs a Person list.

Each step writes a comment on the visit's timeline.

**The dispatcher rule** (`dispatcher_rule.py`). ERPNext's own **Assignment Rule** sends each Needs a Person visit to a dispatcher: the visit
then sits in the dispatcher's ToDo and in "Assigned To Me", and Frappe sends the assignment email and the bell. This app makes one rule
once, **Visits that need a person** (document Task, Round Robin, every day of the week), turned off and with no user in it, like the two offer
Notifications. A rule a company edited, renamed or deleted is never made or changed again.

The rule stays **turned off**, and the app refuses to save it turned on. A rule that Frappe runs on a save closes every ToDo of a visit that
is not Needs a Person, a technician's too, so the visit leaves the technician's Field Service list, and opens again every ToDo of any other
Task that a person closed. Nothing in the rule's conditions can stop that. So the app runs the rule itself, and Frappe still picks the
dispatcher, makes the ToDo and sends the email and the bell. To use it:

1. Open the rule in the Assignment Rule list.
2. Add the dispatcher users to **Users**. That is all: a rule with at least one user hands each Needs a Person visit to a dispatcher, and a
   rule with none hands over nothing. Leave **Disabled** on.

The company may change the rule in that list: Load Balancing in place of Round Robin, the priority. Its **Description** is the text of the
dispatcher's ToDo and email. The days and the conditions are not used, since the app calls the rule's own `do_assignment`.

- A visit goes to Needs a Person (`offers.set_assignment`, which writes it without a save): the app calls `do_assignment` on the visit.
- A visit is anything else, after a save (the Task `on_update`) or after `set_assignment`: the app closes the open ToDos of that visit whose
  `assignment_rule` is this rule, and no other. A technician's ToDo, one a person made, and the ToDos of other Tasks are never touched.
  A visit that goes back to Needs a Person gets a new ToDo and a new email.
- A visit that is saved while it still needs a person keeps its ToDo as it is.
- A rule that fails is logged in the Error Log. The contractor's answer or the office's booking that changed the visit stands.

Frappe's `do_assignment` cancels every ToDo of the visit before it adds the dispatcher's, so a ToDo that someone assigned by hand to a visit
at the moment it goes to Needs a Person is cancelled.

**The Purchase Order** (`purchase_order.py`; [ADR 0020](../../../../docs/adr/0020-contractor-money-follows-erpnexts-buying-flow-po-on-accept-invoice-from-the-po.md)). When a contractor accepts, ERPNext makes a native **Purchase Order** and submits it at once, as
Administrator, and the visit's timeline says "Purchase Order PUR-ORD-... was made for <contractor>, who accepted the visit". The order is a record of what was agreed, not a payment: the contractor is paid on
the Purchase Invoice made from it (see "The Purchase Invoice" below). It is not emailed; the contractor reads it on ERPNext's Purchase Orders portal row, which opens Hub Core's Purchase Orders page ([Purchase Orders and Purchase Invoices](contractor-money.md)). The Assignment Offer keeps its
name in `purchase_order`.

- **Lines.** By the contractor's labor pricing (`pricing.order_lines`): *Flat per visit*, the Visit fee Item once; *Per hour*, the Labor hour Item for the offer's estimated hours; *Visit fee + per hour*, both. Each is at the
  price on the contractor's Price List, and a price made for that contractor wins over a general one (the same prices as the estimate the contractor saw). Extras such as distance or parking are lines the office adds to the invoice.
- **Estimated hours.** Each offer has its own (`estimate_hours`). They start from Support Settings (`contractor_estimate_hours`), or from the Hours of the Book visit picker. Until the contractor answers, the office can
  change them with **Change Hours** on the Assignment Offer (`offers.set_estimate_hours`; needs write on the visit). They count only for the hourly pay types, and the pay estimate the contractor sees before an Accept uses them.
  A rule's own offer may not be given hours whose estimate passes the rule's `max_estimate`; an offer a person booked (`booked_by`) may. The real hours replace them when the office approves the result (see "Result review").
  An offer made before this field existed counts the hours of Support Settings.
- **Company, project, cost center.** The visit's company (blank: ERPNext fills its default) and project, and ERPNext's default cost center. The order is wanted by the visit's planned end, else its planned start, never before today.
- **No price.** A contractor with no pay type, or with no price on its Price List for what the pay type needs, cannot accept online: the Accept is refused with "This job cannot be accepted online. Please call the
  office.", the offer is Withdrawn, and the visit goes on the Needs a Person list. This holds for Field Service, the signed links and the office's Accept button.
- **All or nothing.** The order is made before the offer or the visit is written, in the same request. An order ERPNext refuses (for instance a disabled Item) shows its error and leaves the offer Offered and the visit as it was.
- **A visit that leaves the contractor.** When the visit is saved as Cancelled, or its Contractor is changed or cleared, the order of each contractor that lost it is cancelled if no Purchase Invoice is on it; otherwise it stays
  and the visit's timeline says so. An order ERPNext will not cancel (Closed, On Hold, a payment linked to it) also stays, and the timeline gives ERPNext's reason; the visit's save never fails because of the order. A visit given to a contractor on its form (`record_booking`) has no order, since nothing was agreed through an offer. A second visit is a new visit, a new offer and a new order, which the office books after reviewing the first.

**Result review** (`review.py`, `review_notification.py`; the word is in the [glossary](../../../../GLOSSARY.md)). A contractor's Finish does not complete the job. It leaves the Task in ERPNext's own
status **Pending Review**, with the finish day as Completed On and a **Review Date** three days later (`finish_rules.REVIEW_DAYS`). A staff technician has no review: `phone_visit.complete_visit` still completes the visit.
The claim moves nothing while the job waits. ERPNext's daily job turns a Pending Review Task Overdue once its Review Date has passed and its planned end is behind it; such a Task, which still has a Review Date, is
reviewed the same way (`visits.waiting`). While a job waits, Field Service shows it as "Waiting for review", locked, with the result the contractor sent.

The office reviews on the Task. Each button needs the right to write the Task (ERPNext gives it to the role Projects User; a company narrows it in Role Permissions):

- **Approve result** asks for the hours on site, starting from the contractor's. The Task is Completed with the contractor's result and finish day, and the approver as Completed By; the Task's hooks then close the claim and its Issue.
  The hours are written back to the Task, and, for the hourly pay types, they become the quantity of the Purchase Order's Labor hour line, with ERPNext's own Update Items (`purchase_order.change_labor_hours`, run as
  Administrator). An order that is not submitted or has no Labor hour line is left alone, and the timeline says so. An hourly job with no hours is not approved.
- **Send back** needs a note. The Task goes back to Working with the note in **Review Note**, and the claim to Work In Progress. The note is a field, not only a comment, because Field Service and the Notification read it;
  the timeline also keeps every note. The contractor sees the note above the job, finds the earlier result in the Finish form (the customer's signature is kept, so the customer does not sign again), and finishes it
  again. There is no limit on rounds.
- **Undo approval** (on a Completed contractor job) puts it back to Pending Review, on its finish day, until a Purchase Invoice that is not cancelled exists for its Purchase Order. A claim the approval closed is open again. A claim another visit closed stays Closed, and the Task's timeline says so.
- **Several visits on one claim.** The claim follows the visit that finished last (the latest Completed On, see [Visits](visit.md)), not the one the office approved last. A visit approved after a later-finished one leaves the claim as that visit set it, whether the later one was Partially or Fully Completed.
- A contractor job the office moves out of review by hand on the Task form (for example to Working) loses its Review Date, so it is an open job again and stays one when ERPNext later turns it Overdue.

**Who is told.** Three ordinary Notifications on the Task are made once (`review_notification.py`, like the offer ones; a company edits, turns off or deletes them and they are not made again):

| Notification | Channel, to | State | When |
| --- | --- | --- | --- |
| Contractor result to review | Email, to the CC a company sets (a shared inbox) | off | A contractor Task (Contractor is set) becomes Pending Review; a project Task does not send it. Hub Core names no company, so it is made with an empty CC and turned off: **type your shared inbox address in the CC of its Recipients, then turn it on** |
| Result sent back | Email, to `contractor_email`, with the office's note | on | The Task goes to Working with a Review Note |
| Result approved | Email, to `contractor_email` | off | The Task becomes Completed. A company turns it on |

A site that already made a Notification keeps it as it is. Until the shared inbox is set, the Service Desk's "Results to review" list is the way to find results. Subjects stay under 140 characters.

**Results to review** is a shortcut on the Service Desk workspace (`service/desk/workspace.py`): ERPNext's own Task list, filtered to contractor Tasks (Contractor is set) that are Pending Review (or Overdue) and have a Review Date, with a count. The list shows
how long each has waited (its last change and its Review Date). A site that already has the Service Desk workspace does not get the new shortcut: no migration code is shipped. Add it once by hand, in the
workspace editor (a Shortcut to the DocType Task, view List, filters Status in Pending Review, Overdue; Review Date is set; Contractor is set; count label "{} to review"), or in `bench --site <site> console`:

```python
import json, frappe
from hub_erp.service.desk.workspace import RESULTS_TO_REVIEW as row, WORKSPACE

ws = frappe.get_doc("Workspace", WORKSPACE)
ws.append("shortcuts", row)
blocks = json.loads(ws.content or "[]")
at = next(
	(i + 1 for i, b in enumerate(blocks) if b["data"].get("shortcut_name") == "Visits that need a person"),
	len(blocks),
)
blocks.insert(
	at,
	{
		"id": "shortcut-results-to-review",
		"type": "shortcut",
		"data": {"shortcut_name": row["label"], "col": 4},
	},
)
ws.content = json.dumps(blocks)
ws.save(ignore_permissions=True)
frappe.db.commit()
```

**The Purchase Invoice** (`purchase_invoice.py`). The company makes the contractor's invoice (self-billing), so the contractor types no invoice number (`bill_no` is not asked). ERPNext's own buying flow does the work: the invoice is made from the job's Purchase Order. ERPNext's built-ins checked first: the Purchase Order's own Create → Purchase Invoice stays and works as before; the Supplier portal's own Make Purchase Invoice stays; neither knows whether the office approved the job or whether the job has an invoice, so Hub Core adds only the button and one check.

- **Make Purchase Invoice** is a button on the Task form of an approved contractor job (Completed, Contractor set), next to Undo approval. It shows to a person who may create a Purchase Invoice; the call needs that right and the right to read the Task. It makes a **draft** with ERPNext's own mapper (`make_purchase_invoice`), from the job's Purchase Order (the one the contractor's Accept made), and opens it. The office checks it, may add lines (for example parking), and submits it. A job that already has an invoice (draft or submitted, not cancelled) opens that one: nothing is made twice.
- **One invoice per job, approved first** (`check_purchase_invoice`, the `validate` hook of Purchase Invoice). Every route goes through it: Desk, the API, the Supplier portal's Make Purchase Invoice. It refuses an invoice that bills the Purchase Order of a contractor job when (1) the office has not approved the job's result (its Task is not Completed, or it went to another contractor), or (2) another invoice that is not cancelled bills that order already. The message names the order and the visit, or the invoice. A return invoice (debit note) is not checked, and an invoice of an order that is no contractor job's is not either. Hiding the button would stop none of this, so the check is the rule. A job is found from its Assignment Offer (the accepted offer holds the order and the visit), so an order made before this release is covered with no migration.
- **Extra lines** can be added by the office on the draft, as on any Purchase Invoice. The Supplier portal's invoice copies only the order's lines, and a contractor cannot add more. ERPNext's check against billing above the order stays as the company's Accounts Settings sets it; Hub Core changes no Accounts Settings.
- Undo approval is refused once an invoice that is not cancelled exists for the order (see "Result review"). Cancel or delete the invoice first.

The Purchase Order and Invoice tabs in Field Service come in a later release.

**The links** (`offer_link.py`, `offer_pages.py`). A link is `/contractor-offer?offer=...&action=accept|decline&exp=...&_signature=...`
(a `website_redirects` rule sends it to `offer_pages.open_offer`). The signature is Frappe's `get_signed_params`, an HMAC with
the site's secret over the offer, the action and the expiry, which is the reply time (the offer's `link_expires`); nothing
else is stored. Opening a link
signs no one in and changes nothing: it shows the job (its subject, model, postal code and reply time, not the customer), the pay estimate and how it adds up (the same as Field Service shows: the offer's estimated hours on the contractor's Price List)
and a button that posts the answer (`answer_offer`), so a mail scanner that opens links cannot answer. A link works once,
while its offer is Offered and before its reply time; a used, expired or closed link, or one changed in any part, says so and
changes nothing. The links stay for a contractor who answers from the email without signing in; a contractor who is signed in to Field Service sees the same offer on its Offers tab.

A map of the contractors is not part of this; it would need map points for the addresses.
