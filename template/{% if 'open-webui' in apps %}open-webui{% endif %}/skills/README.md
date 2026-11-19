# Skills

A skill or pinned part is a skill folder (`skills/<name>/SKILL.md`, with any supporting files beside
it) or a doc in a tree of folders (`skills/company/hours.md` has the id `company-hours`). Names use
lower-case letters, digits, `-` and `_`. `agents.yaml` lists the ids an
agent loads on demand (`skills:`) or always has in its prompt (`pinned:`); `just open-webui setup`
makes the listed skills in Open WebUI and removes the ones it made that no agent lists any more.

```markdown
---
name: Returns policy
description: How returns and refunds are handled. Load it for any question about sending a part back.
---

# Returns policy

Instructions the model follows when it loads the skill.
```

A folder `docs/` beside `agents.yaml` is read in place of `skills/` when it is there, with the same rules.

Hub Core ships skills of its own, in `hub/open-webui/skills/`. A name used in both places is an
error. Read `docs/rust/setup.md` in Hub Core, "Skills and pinned parts".
