# Only the agent's own roles count

The framework gives every desk user the automatic roles `All` and `Desk User`. They are not rows that can be taken off a
user: the framework adds them at run time, and its MCP endpoint refuses a user without `Desk User`. On the framework version 16 they may
create records of 23 DocTypes, among them Contact, Address, ToDo, Note, File, Event and Tag. And the framework shares each
user's own User record with that user, with write. The framework has no scope on an API key that the server keeps
([frappe/frappe#44586](https://github.com/frappe/frappe/issues/44586)).

So Hub Core guards the agent users itself (`ai_agents/own_rights.py`), with the framework's own hooks on every DocType.
For an agent user (`hub-ai-<agent>@erp.invalid`, `ai_agents/identity.py`):

- **One record** (`has_permission`): read, create, write, delete, submit, cancel and every other right, custom
  Permission Types included, hold only when one of the user's own roles (its `Hub AI <agent>` role, or a role an
  admin gave it) has the right at level 0. The rows are read as the framework reads them: Custom DocPerm in place of
  DocPerm, and an `If Owner` row counts only on the agent's own records.
- **A list** (`permission_query_conditions`): a DocType its own roles may not read lists no row. One they may read
  only on their own records lists only those. A child table lists only the rows of parents its own roles may read.
- **Shares**: the framework looks for a share after its hooks have said no, so `before_request` and `before_job` make
  the framework's share lookup (`frappe.share.get_shared`) find none for an agent user. A record shared with the agent
  user, or with everyone, is not given to it, and the key cannot set the agent user's password.

In an Ask AI run the agent's call carries a run note, and a read or a list then also needs the note's person's right
([The run note](run-note.md)).

A hook can only refuse what the framework would allow; it never grants. People, Administrator, the Hub's API user and
every other user that is not an agent user are not touched, and their checks read nothing more. An admin's change
in Role Permissions Manager applies on the next call.

## What it does not cover

- A whitelisted method that writes with permission checks skipped (`ignore_permissions`), or reads with no check.
  Such a method must check the caller's rights itself.
- A check on a whole DocType with no record (`frappe.has_permission("Contact", "create")`), for example a query
  report's check of its DocType. The framework calls no hook there, so `All` and `Desk User` still count.
- Fields above level 0 ([What the role controls](index.md#what-the-role-controls)).

If the framework ships server-side scopes on a key, revisit the guard.

## Side records

The framework writes some records for an agent with permission checks skipped, so they need no right of the agent's own:
the Version row of an edit, the ToDo and the notification of an assignment (`assign_to`), and a comment made with
the framework's own "add comment" call (after a check that the agent may read the record).

A side record that is checked needs the agent's own right, given to its role like any other
([First rights](first-rights.md)):

- **File**: an attachment (`upload_file`, or a File the agent makes) needs Create on File. `All` gave it before.
- **Comment**: a Comment the agent makes as a record needs Create on Comment, as before.
- **A share**: assigning a record to a person who may not read it shares the record with them, which needs Share
  on its DocType, as before.

Hub Core's own code makes no record for an agent through the automatic roles.

## Checking it on a site

`ai_agents/__tests__/test_live_own_rights.py` makes an agent user with a key and checks, through the REST API, that
the key may not make a Contact, ToDo or Note, read a record shared with it, set its own password, or list a DocType
its role may not read; that it makes a Task and lists a Customer its role allows; that a right taken away in Role
Permissions Manager stops the next call; and that a person with the same automatic roles still makes a Contact. On a
test site (`erp-app/test-site/test-site.sh`): `bench --site erp set-config allow_tests true`, then
`bench --site erp run-tests --module hub_erp.ai_agents.__tests__.test_live_own_rights`.
