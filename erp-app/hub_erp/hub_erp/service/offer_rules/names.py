# License: MIT
"""The names of an "Offer in Turn" rule that code with no framework reads too (`service/contractors/offer_flow.py`)."""

RULE = "Assignment Rule"
OFFER = "Assignment Offer"
OFFER_IN_TURN = "Offer in Turn"

# What an offer rule does when a party does not reply in time.
NEXT_IN_TURN = "Next in turn"
A_PERSON = "A person"

# The party types the app can offer to. Each has its code in `runner.PARTIES`.
SUPPLIER = "Supplier"
PARTY_TYPES = (SUPPLIER,)
