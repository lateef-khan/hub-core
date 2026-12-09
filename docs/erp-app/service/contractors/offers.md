# Offers

**Offers** (`offers.py`, `offer_flow.py`). When a visit (a Task of a claim or a schedule row) with no contractor and no
Contractor Assignment is saved and its rule offers by itself (`offers.start`, from the runner), whatever ToDos it has, the **merged job** (see [Merged jobs](../../merged-jobs.md);
short queue) after the save offers it to the best-ranked contractor the rule may offer it to. Many saves at once share one
running job and one waiting job. If the job queue Redis loses its list, staff book the visit from the Needs a Person list. The offer is an **Assignment Offer** (`OFFER-#####`; the job as a reference, the party type Supplier and the contractor as the party, its
`party_email` from the Supplier's Email Id (of its primary contact), the rule, Offered, Accepted, Declined, Expired or Withdrawn,
sent on, reply by, the person who booked it, its estimated hours and, once accepted, its Purchase Order), and the visit's Contractor Assignment is Offered. The offer record is the channel; this code sends no
email. The visit's Connections list its offers, and so does the Assignment Offer list (in the Quality sidebar).

The contractor answers in one of three ways, all through the same answer (`offers.answer`), with the same checks: the offer
must still be Offered and before its reply time.

- In [Field Service](../field-service.md#a-contractors-field-service), on the **Offers** tab (`offer_portal.my_offers`, `answer_offer`).
- Staff who hear the answer by phone press **Accept** or **Decline** on the Assignment Offer form (`answer_by_staff`; needs
  write on the visit).
- The contractor opens a signed link (see "The links"). The Notification **New contractor offer** (document Assignment
  Offer, event New, channel Email, to `party_email`, for a Supplier's offer) emails the visit's subject, the reply time, both links, from
  the Jinja method `contractor_offer_links(doc)` (`hooks.py` `jinja`), and an "Open in Field Service" link to the Offers tab. It is made once, turned off
  (`offer_notification.py`); a company turns it on, and changes its text, in the Notification list. It is sent for every new offer, a rule's or the office's.

The office takes an open offer back with **Withdraw** on the Assignment Offer form (`withdraw_by_staff`; needs write on the visit): the offer is Withdrawn, and the
visit goes on the Needs a Person list. The office hears of an Accept or a Decline in the visit's timeline (a comment, with the contractor's reason for a Decline). A
company that wants a bell or an email as well adds an ERP **Notification** on Assignment Offer (for instance event Value Change on `status`); this app ships
none for that.
