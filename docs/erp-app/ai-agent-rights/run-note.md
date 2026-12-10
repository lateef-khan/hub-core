# The run note: who an agent works for

In an [Ask AI](../ask-ai/index.md) run the agent works for the person who asks; in an [agent run by name](../../agno/erp-jobs.md)
it works for the job. The **run note** says who that is, and the ERP checks it on each of the agent's calls. With a
person's note, a read or a list holds only what both the agent and the person may read. The code is
`hub_erp/ai_agents/run_note.py`.

## What it is

A JWT, signed with Ed25519 (`EdDSA`), with the claim names of OAuth token exchange
([RFC 8693](https://www.rfc-editor.org/rfc/rfc8693)):

| Claim | Value |
| --- | --- |
| `sub` | The person who asks; or `job:<the job's method>` |
| `act.sub` | The agent's id, as in `hub-ai-<agent>@erp.invalid` |
| `kind` | `person`: a run for a person in a chat. `job`: a run for a background job, with no person. `program`: a run the Hub program (the chat or the phone) starts for a visitor or a caller, signed with the program's own key ([docs/rust/agno.md](../../rust/agno.md)) |
| `thread` | A person note for a run only: the chat thread |
| `run` | A person note for a run only: the run id the ERP chose. Agno starts only that run, once ([One run](../ask-ai/one-run.md)) |
| `iat` | A person note: when it was made. Agno starts a run with it only in the 30 seconds after |
| `aud` | `hub-agno`, the AgentOS's id: Agno refuses a note for another AgentOS |
| `scopes` | A person note for a run: `["agents:run"]`, the scope Agno's AG-UI route needs. A person note for the [old chats](../ask-ai/old-chats.md): `["sessions:read"]`. A job note: [its own](../../agno/erp-jobs.md#the-job-note) |
| `exp` | A job note: the run's time limit and 60 seconds. A person note: 5 minutes after it is made, for the agent's ERP calls (it starts a run only in its first 30 seconds). nginx (120 seconds) cuts only a quiet answer, so a run that keeps streaming can last longer. Its ERP calls after 5 minutes get 401: it can read nothing more, which fails closed and shows no data |

## Who signs and who checks

- **The ERP signs the person and job notes.** The [Ask AI start route](../ask-ai/one-run.md) makes one note per run, and an ERP job one per run,
  only inside a job the queue worker runs. The private key is the site's
  encryption key run through HMAC-SHA256 with a fixed label, so there is no new secret, and the key opens nothing else.
- **Agno checks it first.** Its own JWT check (`JWT_VERIFICATION_KEY`) takes the note as the run's sign-in, with the site's
  public key. Agno holds no private key, so it can check a note but never make one. Site setup prints the public key, and
  `just erpnext setup` writes it as `AGNO_JWT_VERIFICATION_KEY`.
- **The Hub program signs its own `program` notes**, with its own key. Agno checks them with the program's public key
  (`PROGRAM_JWT_VERIFICATION_KEY`), and the ERP with the same key, which site setup writes to the site config as
  `hub_agno_program_key` ([docs/rust/agno-switch.md](../../rust/agno-switch.md)). The ERP tries the site's key
  first and the program's second, and takes a note the program's key signed only as a program note.
- **The ERP checks it again.** Agno passes the note on, in the `X-Hub-Run-Note` header, with each MCP call of the agent's
  ERP tools. The `auth_hooks` entry `check_request` runs right after the agent's key signs in (`before_request` runs before
  the user is known). It refuses, with 401, a note that was changed, ran out, was signed by another key, names another
  agent, or is of another kind. A good person note keeps its person for that request only. A good job or program note
  keeps no one: the run has the agent's own rights.

The model never sees the note.

## What it changes

[Hub Core's guard](own-roles.md) first lets the agent's own roles decide, as before. Then, when the request has a note:

- **One record**: a read (`read`, `select`) holds only when the person may read the record too
  (`frappe.has_permission(..., user=person)`), User Permissions and shares included. A print, email or share of a record
  shows or hands out the record, so it too holds only when the person may read it.
- **A list**: the agent's conditions and the person's conditions both hold. When a role of the person reads the DocType,
  the person's conditions are `build_match_conditions(doctype, user=person)`. When none does, they are the names of the
  records shared with the person, and no row when none is shared. A role that gives only Select does not count:
  Select lets a person pick a name in a link field, not read the record. A child table lists only rows of parent DocTypes that
  a role of both reads, and of those only the rows under the parent records the person may list.
- **A write** is not changed here: the agent's role decides, as before. An Approve step for every write is the next step.

A call with no note, or with a job or program note, acts with the agent's own rights: a call from Open WebUI, an ERP
job's run, or the chat's or the phone's run.

## Tests

- `ai_agents/__tests__/test_run_note.py`: the claims of both kinds, Agno's check with the public key, each bad note, an
  HS256 forgery made with the public key, a job note made only inside a job, and the auth hook.
- `ai_agents/__tests__/test_own_rights_person.py`: the guard with a person, for one record and for a list.
- `ai_agents/__tests__/test_live_run_note.py`, on a test site: with a person's note the agent's key lists and reads only
  the person's customers, and a person with no Customer role lists only the one Customer shared with them; with none
  it lists its own; a note for another agent, by another key or out of time gets 401.
  `bench --site erp run-tests --module hub_erp.ai_agents.__tests__.test_live_run_note`.
