# Review Workflows

An AI agent may open drafts, so a person has the final say. Each agent signs in as its own ERP user, never a
person's: `hub-ai-<agent>@erp.invalid`, with its own role `Hub AI <agent>` ([AI agent users](ai-agent-users.md)).
What an agent may draft is the rights of its role, which the company sets. Hub Core gives an agent's role no right
itself. The code is `service/review/`; `apply_review` runs on every install and migrate of a site with the ERP and
in site setup, and a second run changes nothing.

A record that can be submitted needs no Workflow: a person's role submits it, and an agent's role should never get
Submit, Cancel, Amend or Delete. Warranty Claim and Task cannot be submitted, so each gets a Workflow ("Warranty
Claim Review", "Task Review").

## The Workflows

- An agent's new record starts in **Proposed**. Only a reviewer's role moves it on: the roles of the `claim_reviewers` row for a claim (to **Open**;
  default Maintenance User and Support Team), the roles of the `visit_reviewers` row for a Task (to **Scheduled**; default
  Projects User). The rows are [role choices](access/index.md#role-choices). An agent's role is none of them.
- A record a person makes starts accepted, Open or Scheduled: only an agent's drafts wait for review. The framework
  puts every new record in the first state and refuses any other, so the `after_insert` hook
  (`workflows.start_accepted`) moves it right after the insert. A user whose name is an agent user's
  (`hub-ai-<agent>@erp.invalid`, `ai_agents/identity.py`) counts as an agent. A Workflow a company made in place of this app's keeps its own first state.
- The transitions have **Allow Self Approval** on, so a person accepts a draft with the Approve
  button, also one that waits under their own name. The gate is the role, not who typed the record. A company that wants two people on every claim unticks Allow Self
  Approval in the Workflow. (A site made before this had it off: the patch
  `hub_erp.service.patches.let_people_accept_their_own_review` turns it on once, in the two Workflows this app
  made, and leaves any other Workflow alone.)
- The ERP's own `status` fields are not touched. A state sets no `status`. The Workflow has **Don't Override
  Status** on, so a list and a form show the real status (Open, Work In Progress, Closed) and not the state.
  "Proposed" shows only while a draft waits: the state is Proposed and the status is still Open
  (`public/js/warranty_claim_list.js` and `task_list.js`, in `doctype_list_js`). A claim a visit closed never
  reads "Proposed".
- A record that was there before the Workflow starts in the accepted state, not in Proposed.
- The Workflows are setup data: made once for a DocType that has none, and not put back after a company
  changes them. They read the company app's [role choices](access/index.md#role-choices), which install after hub_erp, so
  site setup (`site_setup/run.py`) or a migrate makes them, not the install. A later change of a reviewers row does not reach a Workflow made already. A DocType that already has a Workflow keeps it, and an agent is then only as limited as that
  Workflow makes it. Support Team has no right on Warranty Claim in the ERP, so a company grants it before
  its users can accept claims.

## What holds a person's final say

| Rule | Who enforces it |
| --- | --- |
| An agent's claim or Task waits in Proposed | `start_accepted` leaves an agent user's record in the first state |
| Only a reviewer's role moves it on | the framework's server: it checks the transition's role on every save (`validate_workflow`) and on `apply_workflow` |
| An agent cannot make or change a record at all | The agent's own roles: without Create or Write on the DocType, the framework refuses the save. `All`, `Desk User` and shares give an agent user nothing ([Only the agent's own roles count](ai-agent-rights/own-roles.md)) |
| An agent with Write cannot change a record in a state that names no role of its own | Not by default. The framework reads a state's "Only Allow Edit For" only in the browser. A company that wants this ticks **Enforce Only Allow Edit For on the server** in the Workflow ([Workflow guards](workflow-guards.md)) |
| An RMA line is marked received or returned by a person | `service/rma/actions.py` refuses an agent user |

A submitted record needs no more: the framework lets only a user with Submit change it.

## Trail

The record's `owner` is the agent's user. Track Changes is turned on, with a Property Setter, for Warranty
Claim, Task, Quotation, Material Request and Timesheet, where the ERP has it off, so every edit has a Version
row. A DocType that already tracks changes, or that has a Property Setter for it, is left alone.

The Service Desk card "Agent drafts to review" counts the claims in Proposed whose owner is an agent user. A
site made before each agent had its own user had it count one shared user; the patch
`hub_erp.service.patches.count_drafts_of_each_agent` points it at the agent users once, unless the company changed
the card.

## Checking it on a site

`service/review/__tests__/test_live.py` makes an agent user with draft rights and checks that its claim and Task
wait in Proposed, that it cannot move them on, and that people accept them, a person included accepting the claim
or Task they made themselves. It is skipped where the framework is not installed. On a test site
(`erp-app/test-site/test-site.sh`): `bench --site erp set-config allow_tests true`, then
`bench --site erp run-tests --module hub_erp.service.review.__tests__.test_live`.
