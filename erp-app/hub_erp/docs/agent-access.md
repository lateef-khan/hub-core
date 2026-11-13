# Agent access

An AI agent may open drafts, so a person has the final say. It is its own ERPNext user, never a person's:
`hub-agent@erp.invalid`, with the one role `Hub Agent` and no desk access. `apply_agent_access` makes them on
every install and migrate of a site with ERPNext, and a second run changes nothing. Each run sets the user's
one role and its enabled flag again, and the role's rights on the DocTypes below. A DocType the site does not
have yet is skipped, and the next migrate
gives the role its rights on it.

**What the role may do.** It never gets Submit, Cancel, Amend or Delete, on any DocType.

| DocType | Rights of `Hub Agent` | A person's final say |
| --- | --- | --- |
| Issue | Read, Create, Write | None needed: it is the contact log |
| Warranty Claim | Read, Create, Write | The Workflow: "Proposed" to "Open" (a person's own claim starts Open) |
| Task (a visit) | Read, Create, Write | The Workflow: "Proposed" to "Scheduled" (a person's own Task starts Scheduled) |
| Warranty Coverage, RMA | Read, Create, Write | Submit |
| Quotation, Sales Order, Material Request, Purchase Order, Stock Entry, Delivery Note, Sales Invoice, Purchase Receipt | Read, Create, Write | Submit |
| Item, Serial No, Customer, Supplier, Address, Contact, prices, accounts, warehouses, and the Support, Stock, Selling and Buying Settings | Read | The agent changes none |
| Comment | Read, Create | |
| Timesheet | None | It is the technician's own time |

An agent can also assign a record to a person: ToDo is open to every user in ERPNext. The rights are Custom
DocPerm rows, the same as the Role Permissions Manager makes. A DocType that has Custom DocPerm rows no longer
follows the standard permissions that an ERPNext update brings, so a change to ERPNext's own rows for these
DocTypes needs a look. A company app that wants the agent to do more (or less) adds its own rows for other
DocTypes: only the DocTypes in `service/agent_access/rights.py` are put back on every run.

The agent has no API key. Someone who may use it makes one in the user's form (**API Access**, Generate Keys).

**Review Workflows.** A record that cannot be submitted has no Submit to refuse, so Warranty Claim and Task get
a Workflow ("Warranty Claim Review", "Task Review"):

- The agent's new record starts in **Proposed**. Only a person's role moves it on: the roles of the `claim_reviewers` row for a claim (to **Open**;
  default Maintenance User and Support Team), the roles of the `visit_reviewers` row for a Task (to **Scheduled**; default
  Projects User). The rows are [role choices](access.md#role-choices). The agent has none of them.
- A record a person makes starts accepted, Open or Scheduled: only the agent's drafts wait for review. Frappe
  puts every new record in the first state and refuses any other, so the `after_insert` hook
  (`workflows.start_accepted`) moves it right after the insert. A user with the role `Hub Agent` counts as the
  agent. A Workflow a company made in place of this app's keeps its own first state.
- The transitions have **Allow Self Approval** on, so a person accepts a draft with the Approve
  button, also one that waits under their own name. The gate is the role, not who typed the record: the agent has none of those roles, so it can never
  accept a draft, its own or any other. A company that wants two people on every claim unticks Allow Self
  Approval in the Workflow. (A site made before this had it off: the patch
  `hub_erp.service.patches.let_people_accept_their_own_review` turns it on once, in the two Workflows this app
  made, and leaves any other Workflow alone.)
- ERPNext's own `status` fields are not touched. A state sets no `status`. The Workflow has **Don't Override
  Status** on, so a list and a form show the real status (Open, Work In Progress, Closed) and not the state.
  "Proposed" shows only while a draft waits: the state is Proposed and the status is still Open
  (`public/js/warranty_claim_list.js` and `task_list.js`, in `doctype_list_js`). A claim a visit closed never
  reads "Proposed".
- A record that was there before the Workflow starts in the accepted state, not in Proposed.
- The Workflows are setup data: made once for a DocType that has none, and not put back after a company
  changes them. They read the company app's [role choices](access.md#role-choices), which install after hub_erp, so
  site setup (`site_setup/run.py`) or a migrate makes them, not the install. A later change of a reviewers row does not reach a Workflow made already. A DocType that already has a Workflow keeps it, and the agent is then only as limited as that
  Workflow makes it. Support Team has no right on Warranty Claim in ERPNext, so a company grants it before
  its users can accept claims.

**The edit guard.** Frappe reads a Workflow state's "Only Allow Edit For" only in the browser, so an agent that
calls the API could change a record a person had accepted. The `doc_events` entry `"*"` runs
`edit_guard.refuse_agent_edit` on `validate`: a user with the `Hub Agent` role may save a change to a record
that has a Workflow only when the record's saved state names one of the user's roles as an editor. The seeded
states name people, so the agent cannot change a claim or a Task after it makes it, in "Proposed" or after.
It adds a Comment instead. A company that wants the agent to refine its own drafts adds `Hub Agent` as an
editor of "Proposed" in the Workflow. A person's save, and the first save of a new record, are not touched.
A submitted record needs no guard: Frappe lets only a user with Submit change it.
The agent cannot draft a child Task under a parent Task that is in a human-only state ("Proposed" or
"Scheduled"): when the child is saved, ERPNext saves the parent again, and the guard refuses that save. A
person sets the parent link.

**Trail.** The record's `owner` is the agent. Track Changes is turned on, with a Property Setter, for Warranty
Claim, Task, Quotation, Material Request and Timesheet, where ERPNext has it off, so every edit has a Version
row. A DocType that already tracks changes, or that has a Property Setter for it, is left alone.

**Checking it on a site.** `service/agent_access/__tests__/test_live.py` signs in as the agent and checks that
it drafts, cannot submit, cancel or delete, cannot move a claim or a Task out of "Proposed", cannot edit an
accepted claim or a submitted record, and that people can do each of those, a person included accepting the claim
or Task they made themselves. It is skipped where Frappe is not
installed. On a test site (`erp-app/test-site/test-site.sh`): `bench --site erp set-config allow_tests true`,
then `bench --site erp run-tests --module hub_erp.service.agent_access.__tests__.test_live`.
