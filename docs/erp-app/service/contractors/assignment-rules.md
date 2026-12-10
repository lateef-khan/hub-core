# Assignment rules

**Assignment rules.** An offer rule is the framework's **Assignment Rule** (`/app/assignment-rule`, in the Quality sidebar's
Setup; System Manager only, as the framework made it) with the rule type **Offer in Turn** and Offer To **Supplier**
(`service/offer_rules/`, `assignment_rule.py`, `rules.py`). It says how the contractors of a visit are ranked and whether the
visit is offered by itself. Hub Core adds the rule type with a Property Setter (the framework's types, then "Offer in Turn",
written again on each migrate) and the fields below as Custom Fields, made on each migrate.

| Part | Fields |
| --- | --- |
| Applies to | `document_type` (Task for a contractor), `disabled`, `priority`: a visit takes the enabled rule of the highest priority whose conditions it meets; two of the same priority go by name |
| Conditions (blank: every visit) | **Assign Condition**, optional for an offer rule; besides the visit's own fields it may use `value("Item", item_code, "brand")` to read another record and `is_under("Territory", territory, "West")` for a tree (`offer_rules/conditions.py`). Then the section **Contractors**: `offer_brand` (of the visit's model, or of its template), `offer_item_group` (the model is in it or under it), `offer_territory` (the visit is in it or under it), `offer_needs_dealer` |
| Who | `offer_party_type` (Supplier: the enabled Suppliers of the contractor group; an Accept writes the visit's `contractor`) |
| Ranking (section **Ranking**, each step on or off, in this fixed order, then by name) | `use_preferred` (the preferred contractors of the visit's customer, else of its dealer, first, `rules.preferred_party`), `use_area` (those who serve the area next) with `area_required` (leave out those outside the area, not a preferred one) and `postal_prefix_length` (how many characters of the visit's postal code are compared; 0: all), `use_skills` (every must-have skill first, then more nice-to-have skills) with `must_have_required` (leave out those who lack a must-have), `use_price` (the lower estimate next) with `max_estimate` (leave out an estimate above it; 0: no limit). A new rule has the four steps on and nothing left out |
| Offer the job by itself | `offer_by_itself`; `offer_preferred` (to a preferred contractor), `offer_others` (to the others), `offer_skill` (the others only with this skill); `offer_reply_days` (default 2); `offer_after_limit` (Next in turn, the default, or A person); `offer_max_offers` (default 3) |

**The framework does not run an offer rule.** It runs every enabled Assignment Rule of a record's DocType on each save, and
that run would stop at the visit's first ToDo and close or open again every ToDo of the visit, the technician's too. Hub
Core's class extension of Assignment Rule (`offer_rules/offer_rule.py`, `hooks.py` `extend_doctype_class`) says an offer rule
does not apply today, so the framework skips it. Hub Core runs it instead (`offer_rules/runner.py`): on each save of a record whose
DocType has an enabled offer rule (the `"*"` `on_update`), and each hour for the reply time. The live test
`offer_rules/__tests__/test_live_offer_rule.py` runs a real save with an offer rule on, so a framework update that
renames the methods the extension changes fails it. The extension requires Assign Condition and Assignment Days of
the framework's rule types on the server, as its form does, since the Property Setters that free an offer rule of them
work in the browser only.
