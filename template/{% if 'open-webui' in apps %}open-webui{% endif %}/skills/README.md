# Skills

One folder for each skill or pinned part: `skills/<name>/SKILL.md`, and any supporting files
beside it. `<name>` uses lower-case letters, digits, `-` and `_`. `agents.yaml` lists the names an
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

Hub Core ships skills of its own, in `hub/open-webui/skills/`. A name used in both places is an
error. Read `rust/README.md` in Hub Core, "Skills and pinned parts".
