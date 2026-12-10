# The links

**The links** (`offer_link.py`, `offer_pages.py`). A link is `/contractor-offer?offer=...&action=accept|decline&exp=...&_signature=...`
(a `website_redirects` rule sends it to `offer_pages.open_offer`). The signature is the framework's `get_signed_params`, an HMAC with
the site's secret over the offer, the action and the expiry, which is the reply time (the offer's `link_expires`); nothing
else is stored. Opening a link
signs no one in and changes nothing: it shows the job (its subject, model, postal code and reply time, not the customer), the pay estimate and how it adds up (the same as Field Service shows: the offer's estimated hours on the contractor's Price List)
and a button that posts the answer (`answer_offer`), so a mail scanner that opens links cannot answer. A link works once,
while its offer is Offered and before its reply time; a used, expired or closed link, or one changed in any part, says so and
changes nothing. The links stay for a contractor who answers from the email without signing in; a contractor who is signed in to Field Service sees the same offer on its Offers tab.
