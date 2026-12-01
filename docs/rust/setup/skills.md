# Skills and pinned parts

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
