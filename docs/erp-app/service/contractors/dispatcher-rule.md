# The dispatcher rule

**The dispatcher rule** (`dispatcher_rule.py`). The ERP's **Assignment Rule** sends each Needs a Person visit to a dispatcher: the visit
then sits in the dispatcher's ToDo and in "Assigned To Me", and the framework sends the assignment email and the bell. This app makes one rule
once, **Visits that need a person** (document Task, Round Robin, every day of the week), turned off and with no user in it, like the two offer
Notifications. A rule a company edited, renamed or deleted is never made or changed again.

The rule stays **turned off**, and the app refuses to save it turned on. A rule that the framework runs on a save closes every ToDo of a visit that
is not Needs a Person, a technician's too, so the visit leaves the technician's Field Service list, and opens again every ToDo of any other
Task that a person closed. Nothing in the rule's conditions can stop that. So the app runs the rule itself, and the framework still picks the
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

`do_assignment` cancels every ToDo of the visit before it adds the dispatcher's, so a ToDo that someone assigned by hand to a visit
at the moment it goes to Needs a Person is cancelled.
