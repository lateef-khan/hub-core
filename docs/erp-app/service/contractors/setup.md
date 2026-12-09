# Setup: fields, starting setup, labor pricing and skills

**Custom fields** (made by `service.apply.apply_service_fields` on every install and migrate; a second run changes nothing):

| Where | Field | Is |
| --- | --- | --- |
| Supplier, section "Contractor", after `image` (shown only for a Supplier of the contractor group, `public/js/supplier.js`) | `postal_code_prefixes` (Small Text) | The area it serves: a visit whose postal code starts with one of these, separated by commas or spaces, is in it. Spaces and case do not count |
| | `contractor_territories` (Table MultiSelect of Territory Item) | The area too: a visit in one of these territories, or in one under it |
| | `contractor_skills` (Table MultiSelect of `Contractor Skill`, a Link Service Skill) | What it can do, such as the models it is certified to repair |
| | `labor_pricing` (Per hour, Flat per visit, Visit fee + per hour) | How it charges. The company picks it for each contractor |
| Task (the visit), after `territory` | `contractor` (Link Supplier) | The contractor that takes the visit. Filled by Book visit; the field offers only the contractor group |
| | `no_contractor_reason` (Small Text) | Why no contractor takes it. Shown while there is no contractor |
| | `dealer` (Link Customer, from the unit's `Serial No.dealer` when empty) | The dealer of the unit. Its preferred contractors rank first when none of the visit's own customer's hold for the visit's area |
| | `assignment_status` (Offered, Accepted, Needs a Person, Booked by a Person; read only) | Where the offers of an assignment rule stand. Blank: no rule offered it, or the visit closed before a contractor took it |
| | `assignment_note` (Small Text, read only) | Why the visit needs a person |
| | `contractor_hours` (Float), `other_parts_used` (Small Text), `customer_not_present` (Check), `not_present_reason` (Small Text) | What the contractor writes in Field Service's Finish form besides Work Done and the signature (see [Field Service](../field-service.md#a-contractors-field-service)) |
| | `contractor_email` (Data, from the contractor's `email_id`, read only), `review_note` (Small Text, read only) | Where the contractor's Notifications go, and why the office sent a result back (see "Result review") |
| | `required_skills` (Table of `Required Skill`: a Service Skill and Must have or Nice to have) | The skills a contractor needs for the visit. Its model's skills are added (see "Skills") |
| Support Settings, section "Contractors" | `contractor_group` (Link Supplier Group) | Who the contractors are |
| | `contractor_visit_fee_item`, `contractor_labor_hour_item` (Link Item) | The two service Items whose prices are a contractor's fee for one visit and its rate for one hour |
| | `contractor_estimate_hours` (Float, default 1) | The hours of a visit an estimate counts, and the hours a new offer starts with. The person who books can change them, and so can the office on the offer until the contractor answers |
| | `contractor_model_skill_importance` (Must have, Nice to have; default Nice to have) | How much a visit needs its model's skills |
| Customer, section "Preferred Contractors", at the end of the form | `preferred_contractors` (Table of `Preferred Contractor`: a contractor, a priority, 1 first, and an optional area of postal code prefixes or a territory) | The contractors this customer wants its visits to go to first. A row with an area holds only for a visit in it |

**The starting setup** (`service/contractors/seeds.py`): the Supplier Group **Contractors** and the non-stock Items **Visit fee**
(Nos) and **Labor hour** (Hour, in the Item Group Services), named in the three settings. Site setup makes them right after the wizard (`service.apply.seed_service`); a migrate runs them again, with no change when they are there. Each is made once, the first time its
setting has never been saved, and only once the ERP's setup has made the root Supplier Group and the Item Group Services. A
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
