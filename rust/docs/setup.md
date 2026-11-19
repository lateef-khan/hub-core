# setup settings

`hub-agents setup` runs once, on demand, and is safe to run again: it finds every item by name and
writes only what differs. An item that fails is logged and skipped; the exit status is then 1.
Standard output holds only `OPENWEBUI_<ACCOUNT>_TOKEN=<key>` and `OPENWEBUI_<ACCOUNT>_PASSWORD=<password>`
lines, two for each service account (`OPENWEBUI_HUB_TOKEN`, `OPENWEBUI_HUB_PASSWORD`); everything else is
on standard error. A run sets an account's password only when the environment holds none for it
(`OPENWEBUI_<ACCOUNT>_PASSWORD`); with one, it signs in with it and leaves the password alone, because a
new password would end the sign-in of the running program. A stored password the account does not take
is an error that says to empty it and run again. The service accounts go in a
`Service accounts` group, the only group setup lets make API keys. An account at `@service.local`
that `agents.yaml` no longer lists is removed, so the two accounts the `hub` account replaced go at
the next run; no other address is touched.

| Setting | Meaning |
|---|---|
| `OPENWEBUI_SETUP_URL` | Open WebUI's address (required) |
| `OPENWEBUI_SETUP_TOKEN` | An administrator's API key (required) |
| `OPENWEBUI_SETUP_AGENTS` | Path of the company's `agents.yaml` (required); prompt files are named relative to its folder |
| `OPENWEBUI_SETUP_HUB_DIR` | Hub Core's Open WebUI folder (required); `tools/*.py` are Python tools, `filters/*.py` are filters that apply to every model, and `skills/` holds skills and docs (see "Skills and pinned parts") |
| `OPENWEBUI_SETUP_COMPANY_TOOLS` | The company's own Python tools, `*.py`; blank means none |
| `OPENWEBUI_SETUP_COMPANY_FILTERS` | The company's own Python filters, `*.py`; blank means none. A filter runs only for the agents that name it under `filters:` |
| `OPENWEBUI_SETUP_LOGO` | The brand logo, a PNG, JPEG, GIF or WebP file; it becomes the picture of every agent model and is updated when the file changes. An SVG, or any other type, stops the program (Open WebUI refuses SVG pictures and turns an invalid one into no picture). Blank leaves Open WebUI's default picture |
| `OPENWEBUI_SETUP_TERMINAL_KEY` | The key Open WebUI signs in to the Hub terminal with (compose passes `OPENWEBUI_TERMINAL_API_KEY`, and only while `OPENWEBUI_TERMINAL_ENABLED` is `true`). Blank while an agent has `terminal: true` is a failed item that names `OPENWEBUI_TERMINAL_API_KEY` and says the terminal must be on; with no such agent it is not read |
| `OPENWEBUI_SETUP_TERMINAL_URL` | The Hub terminal's address as Open WebUI reaches it; blank means `http://open-terminal:8000`, the compose service |

A header of a server in `agents.yaml` names the environment variable that holds its value; a missing
one stops the program.

An `agent_headers` header gives each agent its own value instead: the connection `<server>-<agent>`
sends the variable `<NAME>_<AGENT>`, the agent id in upper case with `-` as `_`
(`ERPNEXT_AGENT_AUTH` gives `ERPNEXT_AGENT_AUTH_MAIL_DRAFTER` to the agent `mail-drafter`). The name
comes from the id, so one agent cannot be given another agent's value by a typo. A missing value is
a failed item that names the variable, and that agent's saved connection is kept as it is; the other
agents go on. The file is refused when two agents that send their own value give the same variable
(`mail-drafter` and `mail_drafter`), or when such an agent's id holds anything but lower-case
letters, digits, `-` and `_`. ERPNext uses it so each agent reads as its own ERPNext user (see
`erp-app/hub_erp/docs/ai-agent-users.md`).

`hub-agents agent-keys [<NAME>]` reads `agents.yaml` only (`OPENWEBUI_SETUP_AGENTS`; no other setting)
and prints `<agent> <NAME>_<AGENT>` for each agent that uses a server whose `agent_headers` names
`<NAME>`, or every `agent_headers` name when there is no `<NAME>`. It changes nothing. `just
open-webui agent-keys <env> [<NAME>]` runs it (in production logged in to ghcr.io with Hub Core's key,
so the private image is pulled when it is not on the server yet). `just erpnext setup` calls that with
`ERPNEXT_AGENT_AUTH`. `just open-webui setup` calls it without a name and passes exactly the variables
it prints from `secrets/<env>.env` into the setup container; no other agent key goes in.

```yaml
base_model: <provider model id>     # hidden record, granted to every group; the agents' model unless one names its own
task_model: <model id>              # optional: runs Open WebUI's titles, tags and follow-ups
servers:
  <id>: { url: <mcp url>, headers: { <Header>: <ENV_NAME> }, agent_headers: { <Header>: <ENV_NAME> } }
service_accounts: [hub]
agents:
  <agent>:
    model: <id>
    name: <shown name>
    base_model: <provider model id> # optional: this agent's own model; default is the top-level base_model
    effort: low                     # optional: low, medium or high; default is Open WebUI's own
    fallback_models: [<provider model id>]   # optional: hidden copies of this agent on these models, in order (see below)
    prompt: <file>
    groups: [<role>]                # one Open WebUI group per role, named like it
    tools: { <server>: [<tool>] }   # one connection <server>-<agent>, filtered to these tools
    python_tools: [<id>]
    filters: [<id>]                 # company Python filters that run for this agent only (see below)
    skills: [<name>]                # loaded on demand: a skill or doc whose id is <name>
    pinned: [<name>]                # always in the prompt: a skill or doc whose id is <name>
    compact_token_threshold: 60000  # optional: summarize a chat longer than this many tokens
    terminal: true                  # optional: the Hub terminal (see below); default false
```

The agents the Hub's program asks (guest, phone) list `Service accounts` in `groups`. Open WebUI
answers "Model not found" to a user who has no read grant on the model and on every model it is built
on, and that group is the one the `hub` account is in. Setup also grants the group the base model and
the Python tools those agents name.

### Company filters

A company's Open WebUI Filter (a Python `class Filter`) is the company's own code and lives in the
company's repository, in the folder `OPENWEBUI_SETUP_COMPANY_FILTERS` names (`open-webui/filters/`,
next to `open-webui/tools/`). Setup installs each file there as a filter that is on but not global,
and `filters: [<id>]` on an agent, where the id is the file name without `.py`, sets the filters of
that agent's model (`meta.filterIds`) and no other. The key is how setup owns the list: an agent
without it has none, and takes away one that an earlier run set. A name with no file in the folder
is a failed item for that agent, which is then not updated; the exit status is 1. Hub Core's own
filters in `hub_dir/filters/` stay global, are not named in `agents.yaml`, and an id is not used
by a Hub Core filter and a company one both.

The phone agent's Filter gets the warm-up message and its `caller_number` chat variable (see the
warm-up under the phone settings).

### A model and a reasoning effort for one agent

Every agent is built on the top-level `base_model`, unless it names its own `base_model:`. A company
can run its administrators' agent on a stronger model and leave the others on the cheaper one. Setup
makes the record of every model an agent is built on hidden and readable by every group, the way it
does for the top-level one, and builds each agent's model on its own.

`effort:` is `low`, `medium` or `high`; any other word stops the program with a message that names
the three. It is how much the model reasons before it answers: a phone agent on `low` answers faster.
A provider takes the effort in one form for each API, so setup writes the form of the AI connection
the agent's base model is served by (admin settings, AI connections, the connection's API type):

| The connection's API type | What setup writes in the model's params | What the provider gets |
|---|---|---|
| Chat completions | `reasoning_effort: low` | `"reasoning_effort": "low"` |
| Responses | `custom_params: {reasoning: {effort: low}}` | `"reasoning": {"effort": "low"}` |

The form follows the connection, not the model's name, so two agents on two connections each get
their own. A Responses connection refuses `reasoning_effort` (OpenAI: "In the Responses API, this
parameter has moved to 'reasoning.effort'"), and Open WebUI v0.13.0 puts a model's `custom_params`
into the request as they are (`utils/payload.py`, `apply_model_params_to_body_openai`). Setup reads the
connections and the model list from Open WebUI. If it cannot tell which connection a base model uses,
the agent's effort is left as saved and the item is reported as failed.

Without `effort:` the agent's model carries neither form, so the provider's own default applies, and
an effort that setup set earlier is taken away at the next run. The same run takes away the form
of the other API type, so a model that an older setup gave `reasoning_effort` on a Responses connection
is fixed by running setup again.
Setup owns these two places (`reasoning_effort` and `custom_params.reasoning.effort`); every other
param a person set by hand in Open WebUI stays, and so does the rest of `custom_params`. Both keys are
kept in `agents.yaml`, so a new Open WebUI server gets them at its first `just open-webui setup`.

### Fallback models for one agent

Open WebUI v0.13.0 cannot run an agent on another base model for one request, and it does not retry a
failed provider call. `fallback_models:` is the way around it: setup makes one hidden copy of the agent
for each listed model. The copy has the same prompt, tools, filters, skills, pinned parts, groups,
terminal and chat length, and the effort in the form of that model's connection; only the base model
differs. Its id is `<agent model id>-fallback-<model id>` (the model id in lower case, with any character
Open WebUI does not take in an id turned into `-`), for example `phone-fallback-gpt-6-sol`; its name is
`<name> (fallback <model id>)`. The copies use the agent's own tool connections, and each fallback model
is hidden and readable by every group like any other base model.

A copy whose model leaves the list is removed at the next run; setup finds the copies by the prefix
`<agent model id>-fallback-`. A model that is blank, the agent's own base model, or gives the same copy
id as another entry (`OpenAI/GPT-5` and `openai:gpt-5`, say) stops the program with a message. The phone reads the same list from `OPENWEBUI_PHONE_FALLBACK_MODELS` (comma
separated, blank means none) and asks the copies in that order after its own model fails.

### Open WebUI's built-in tools

Open WebUI v0.13.0 gives every model its own tools unless the model's `meta.builtinTools` switches
them off (a switch it does not find is on). One of them, `ask_user`, asks the person in the browser a
multiple-choice question and waits up to 120 seconds for a click. A phone call and a chat the program
asks have no browser, so a turn that reached it stalled until the wait ran out.

An agent that sets `builtin_tools` in `agents.yaml` keeps on only the tools it lists, and setup
switches every other one off. An agent without the key keeps Open WebUI's defaults, untouched. Set the
key on an agent nobody sits at a screen for (the phone and guest agents):

```yaml
agents:
  phone:
    builtin_tools: []                   # none: `user_input` and the rest are off
  staff:
    builtin_tools: [time, web_search]   # only these two are on
```

The names are `automations`, `calendar`, `channels`, `chats`, `code_interpreter`, `image_generation`,
`knowledge`, `memory`, `notes`, `notifications`, `subagents`, `tasks`, `time`, `tools` (Tool
Creation), `user_input` and `web_search`; any other name makes `agents.yaml` refuse. The skills tool follows `skills` (above). The
tools that read uploaded files are left as they are, because setup turns uploads on for every agent. A
switch of an agent that sets the key and was changed by hand in Open WebUI is put back at the next run;
an agent without the key is never changed.

### Skills and pinned parts

Skills are kept in Open WebUI, in one scheme. A company keeps them under `open-webui/skills/` beside
`agents.yaml` (or under `open-webui/docs/`, which is read instead when that folder exists); Hub Core ships its own the same way, in `hub/open-webui/skills/` (the image's
`/opt/hub/open-webui/skills/`). The names are lower-case letters, digits, `-` and `_`. The skill's id in
Open WebUI comes from where it is, with the folder names joined by `-`:

| What is in the folder | Id |
|---|---|
| `skills/vat-rules/SKILL.md` (a skill folder: its supporting files go with it) | `vat-rules` |
| `skills/company/hours.md` (a doc in a tree folder) | `company-hours` |
| `skills/service/index.md` (a folder's own doc is its `index.md`) | `service` |
| `skills/tax/vat/SKILL.md` (a skill folder inside a tree folder) | `tax-vat` |

A folder with a `SKILL.md` is a skill folder: everything under it belongs to that skill, and a doc
inside it is not read as another. Any other folder is a tree folder: setup reads its `.md` files and
goes into its folders, and ignores other files. A `.md` file whose id is not a valid name (such as
`README.md`) is for people and is ignored. Two docs with the same id, wherever they are (a doc and a skill
folder, or Hub Core's and the company's), are an error that names both paths. Each doc starts with a head
between two `---` lines that holds `name:` (the id when it has none) and `description:`, then the
instructions; other keys are left to the model. Setup uploads a doc to Open WebUI as that skill's
`SKILL.md`.

```markdown
---
name: Returns policy
description: How returns and refunds are handled. Load it for any question about sending a part back.
---
```

An agent names skills in two ways. They are not the same thing, and a name cannot be both for one agent
(`agents.yaml` is refused):

| Key | What it does |
|---|---|
| `skills: [..]` | **Loaded on demand.** Setup makes each listed skill in Open WebUI and lets the groups of the agents that list it read it. Open WebUI's skills tool lists, to the model, every skill the person may read (its name and description) and loads one when the task calls for it. Which skills a person sees is decided by group access, not by the model |
| `pinned: [..]` | **Always loaded.** Setup writes the model's system prompt as the agent's prompt file, then the text of each pinned part (what `SKILL.md` says after its head), in the order listed, each after a blank line. The text is there from the first turn, and no prompt repeats it. A part that no agent lists under `skills` is not made in Open WebUI |

How setup applies them, every run (safe to run again; it writes only what differs):

- Each listed skill is made or updated with `SKILL.md` and its supporting files, and read access for the
  groups of the agents that list it. The `description` is required: the model reads it to decide whether to
  load the skill.
- Open WebUI's skills tool is **on** for the model of an agent that lists skills and **off** for one that
  lists none. Group access decides who may load what, not the model: a person who is in the groups of
  two agents sees the skills of both in either agent's chats.
- Setup labels each skill it makes `hub-setup`. A skill with that label that no agent lists any more is
  deleted. A skill without it (a person made it in Open WebUI) is never changed or deleted, and a listed
  name that is already taken by such a skill is a failed item that says so.
- A listed skill with no skill folder or doc, a skill with no description and a pinned part with none are failed
  items; the rest goes on. A pinned part with none leaves the agent's model as it was.
- Open WebUI also offers the skills tool's `create_skill` and `update_skill_files` to the people who
  may write skills (administrators); a skill setup made is put back as the files say at the next run.

What this relies on, read in Open WebUI v0.13.0 and run against it: the skills API (`/api/v1/skills`:
create with `files`, `meta.tags` and `access_grants`; an update needs `expected_version_id`, which
setup takes from the skill it just read, and leaves the readers alone, so setup sets changed readers
with `/api/v1/skills/id/<id>/access/update`; the export gives the files, which is how an unchanged skill is
told from a changed one; names are unique, ids are `[a-z0-9_-]+`), `meta.builtinTools.skills` of a model
(a switch Open WebUI does not find is on), and the middleware that adds an `<available_skills>` list of
the skills the person may read when the model's skills tool is on, and none when it is off.

### The Hub terminal

An agent with `terminal: true` opens the Hub terminal in its chats: Open Terminal in one container
(`terminal-image/README.md`), where the agent runs Python to make Excel files and charts. Setup makes
one connection in Open WebUI's terminal settings, `hub-terminal`, and sets `meta.terminalId` of each
such agent's model to it. The connection is readable by the groups of the agents that have the
terminal and by no one else, so a person outside those groups does not see the terminal in the chat or
reach it through Open WebUI, and the rules for using it live in the terminal (its `AGENTS.md`), not in
the agents' prompts. The recipes for Excel files and charts are Hub Core's skill `excel-and-charts`: the agent
with `terminal: true` lists it under `skills`. With no agent that has `terminal: true`, setup removes the
connection and the agents' terminal; another terminal connection, or a terminal a person chose for a
model by hand, is kept. Start the terminal before setup (`just open-webui up`): Open WebUI reads the
terminal's API description when it saves the connection.

### What setup sets in Open WebUI for every company

Open WebUI v0.13.0 reads each of these from its database after its first start, so an environment
variable only seeds an empty database. Setup reads each one, and writes it only when it differs, so a
company that changed one by hand has it set back at the next run.

| What | Value | Where |
|---|---|---|
| Tool calling of every agent model | native | the model's `params.function_calling` |
| Skills tool of every agent model | on for an agent that lists `skills`, off for one that lists none | the model's `meta.builtinTools.skills` |
| Other built-in tools of an agent model that sets `builtin_tools` | on only for the ones it lists, off for the rest; `user_input` (Open WebUI's `ask_user`, which waits up to 120 s for a click in a browser) is off unless listed. An agent without the key is left as it is | the model's `meta.builtinTools.<tool>` |
| Files in the prompt, citations, uploads | off, off, on | the agent models' `capabilities`: files are read whole by Open WebUI's grep tools, which it offers while uploads are on and files in the prompt are off |
| Memories in the system prompt | off | admin settings, `ENABLE_MEMORY_SYSTEM_CONTEXT` |
| Splitter, chunk size, overlap, top K | `token`, 2000, 200, 15 | retrieval settings |
| Embedding and the vector database for files | bypassed: files are stored as text | retrieval settings, `BYPASS_EMBEDDING_AND_RETRIEVAL` |
| Context compaction | on (Open WebUI summarizes a chat that passes 80000 tokens; an agent can lower this with `compact_token_threshold`) | chat settings |
| Autocomplete, tags generation, retrieval query generation, follow-up generation | off, off, off, off (each costs model calls) | task settings, `ENABLE_AUTOCOMPLETE_GENERATION`, `ENABLE_TAGS_GENERATION`, `ENABLE_RETRIEVAL_QUERY_GENERATION`, `ENABLE_FOLLOW_UP_GENERATION` |
| Task model | the `task_model` of `agents.yaml`, when it names one | task settings |

Setup never sets these, because they belong to the company: the embedding engine and model
(`RAG_EMBEDDING_ENGINE`, `RAG_EMBEDDING_MODEL`, or Admin Panel > Settings > Documents), the agent
models, web search, the PGVector database, and the document readers (Tika, Docling). The Hub terminal
is off until a company turns it on (`terminal-image/README.md`).
