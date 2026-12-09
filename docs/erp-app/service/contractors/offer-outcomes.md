# What an answer does

Then:

- **Accept** makes the contractor's Purchase Order first (see "The Purchase Order"), then writes the contractor on the visit; its Contractor Assignment is Accepted, and the Notification "Contractor job accepted", once a company turns it on, emails the job. The
  answer saves the offer (not a direct write), so a Notification on an Assignment Offer sees it. The contractor picks the day of the visit in Field Service.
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
- A visit saved with a new contractor (the Contractor field of its form), or made with its contractor already set (a
  company's sync, for one), records an **Accepted** offer to that contractor (`offers.record_booking`, once per contractor and visit), so every contractor that was given the visit has
  an Accepted offer however it got it. Field Service reads them to show a visit taken away as Cancelled. The Notification
  **New contractor offer** is made with the condition `doc.status == "Offered"`, so a booking sends no Accept link. A booking
  has no reply time, so it is no offer: it does not count toward the most offers, and a visit whose contractor is
  cleared is offered again. A site with bookings, or the Notification, from an earlier release needs a one-time update by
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
