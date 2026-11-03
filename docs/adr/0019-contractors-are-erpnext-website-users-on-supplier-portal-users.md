# Contractors are ERPNext website users on Supplier Portal Users

A Contractor signs in to Field Service as an ERPNext website user whom the office added to the Portal Users of the contractor's Supplier. Each person has their own login, so every change on a Job names the person who made it. Whoever may edit the Supplier, by ERPNext's own rule, adds and removes the logins. A Contractor cannot sign themselves up: a person who makes an account on the site is a Customer, and Field Service tells a Customer it is for field staff and contractors (a permission error).

A Contractor user has no right on a Task, a Warranty Claim, an Address or a Contact, and is given none. Every Contractor call checks the person's Supplier on every request (a Supplier of the contractor group, not disabled, that lists the person in its Portal Users) and that the Job is one of that Supplier's, and only then reads and writes with the permission check skipped. The change is still saved as the person's own user. Nothing is cached, so disabling the Supplier, moving it out of the group or removing the person from its Portal Users ends the access at the next request, with no log-out step.

Everyone at a Contractor sees all of its Jobs: the office gives a Job to the company, and the company decides who goes. A person who works for two Contractors has one list with a Company column and filter, as ERPNext's own supplier portal does.

We did not give each Contractor one shared login (no name on a change), add a Contractor admin who invites colleagues (new code the office does not need), build a sign-up form the office approves, or give website users rights on Task (it would show a Contractor every Job).
